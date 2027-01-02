"""Bounded application reset and headless debugging in the offline ARM sandbox."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
from time import perf_counter_ns

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs
from unicorn import (
    UC_ARCH_ARM,
    UC_HOOK_CODE,
    UC_HOOK_MEM_INVALID,
    UC_HOOK_MEM_WRITE,
    UC_MEM_WRITE_UNMAPPED,
    UC_MODE_MCLASS,
    UC_MODE_THUMB,
    UC_PROT_EXEC,
    UC_PROT_READ,
    UC_PROT_WRITE,
    Uc,
    UcError,
)
from unicorn import arm_const as arm

BASE = 0x1001F400
SRAM = 0x20000000
VECTOR_OFFSET = 0x200
VPP_OFFSET = 0x140
VTOR = 0xE000ED08
CPACR = 0xE000ED88
FPU_ACCESS = 0x00F00000
VECTOR_MIRROR = 0x41000000
RESET_PROFILES = ("sdk-application-handoff", "watchdog-zero-hypothesis")
LIMIT = 4096
READY_TO_SLEEP = 0x4100001C
MAILBOX_CONFIG = 0x50000058
IRQ_ROUTE_MASK = 0x4100115C
SYMBOLS = {
    READY_TO_SLEEP: "APPUC_RTGTS_SW",
    MAILBOX_CONFIG: "ESEC_MB_CONFIGURATION",
    IRQ_ROUTE_MASK: "INT_CTRL_MASK_APPUC_SECURE_ELEMENT_INTERRUPTS",
    VTOR: "SCB_VTOR",
    CPACR: "SCB_CPACR",
    VECTOR_MIRROR: "APPUC_VECTOR_TABLE_OFFSET",
    0x41024024: "STANDBY_UNMASKED_PORD_INTERRUPT",
}
DEBUG_PLAN = "bilresa-reset-debug-plan/1"


class ResetProbe:
    """A Cortex-M4 reset experiment. Other MMIO fails closed."""

    def __init__(
        self,
        image: bytes,
        *,
        model_sleep_flag: bool = False,
        trace_instructions: bool = False,
        mailbox_irq: int | None = None,
        irq_route: int | None = None,
        reset_profile: str | None = None,
        model_cpacr: bool = False,
    ):
        if mailbox_irq is not None and (
            type(mailbox_irq) is not int
            or not 0 <= mailbox_irq <= 3
            or not model_sleep_flag
        ):
            raise ValueError(
                "Mailbox IRQ seed requires the sleep flag model and a value 0�3"
            )
        if irq_route is not None and (
            type(irq_route) is not int or not 0 <= irq_route <= 7 or mailbox_irq is None
        ):
            raise ValueError(
                "IRQ-route experiment needs a mailbox seed and route bits 0-7"
            )
        self.sp, self.reset = struct.unpack_from("<II", image, VECTOR_OFFSET)
        if not (SRAM < self.sp <= SRAM + 0x48000 and self.sp % 8 == 0):
            raise ValueError("unexpected startup stack pointer")
        if not (self.reset & 1 and BASE <= self.reset - 1 < BASE + len(image)):
            raise ValueError("reset vector does not enter Thumb application code")
        if reset_profile is not None and (
            reset_profile not in RESET_PROFILES or irq_route is None
        ):
            raise ValueError("A reset profile requires an explicit IRQ route")
        self.vtor = None
        if reset_profile == "sdk-application-handoff":
            (vpp,) = struct.unpack_from("<I", image, VPP_OFFSET)
            if vpp << 8 != BASE + VECTOR_OFFSET:
                raise ValueError("Image VPP disagrees with the SDK application vector")
            self.vtor = vpp << 8
        elif reset_profile == "watchdog-zero-hypothesis":
            self.vtor = 0
        if model_cpacr and reset_profile is None:
            raise ValueError("CPACR model requires an explicit reset profile")
        # POR/application handoff is documented by the SDK FPU clear.
        # Watchdog zero remains an explicit architectural-reset hypothesis.
        self.cpacr = 0 if model_cpacr else None
        self.reset_profile = reset_profile
        self.vector_mirror = None
        self.image = image
        self.core = Uc(UC_ARCH_ARM, UC_MODE_MCLASS | UC_MODE_THUMB)
        self.core.ctl_set_cpu_model(arm.UC_CPU_ARM_CORTEX_M4)
        page = self.core.ctl_get_page_size()
        start = BASE // page * page
        end = (BASE + len(image) + page - 1) // page * page
        self.ram_size = (self.sp - SRAM + page - 1) // page * page
        self.core.mem_map(start, end - start, UC_PROT_READ | UC_PROT_EXEC)
        self.core.mem_write(BASE, image)
        self.core.mem_map(SRAM, self.ram_size, UC_PROT_READ | UC_PROT_WRITE)
        self.core.reg_write(arm.UC_ARM_REG_SP, self.sp)
        self.core.reg_write(arm.UC_ARM_REG_PC, self.reset)
        self.disassembler = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
        self.instructions = 0
        self.pc = self.reset & ~1
        self.fault = None
        self.pause_reason = None
        self.breakpoint = None
        self.watchpoint = None
        self.timeline = []
        self.ready_to_sleep = None
        self.mailbox_irq = mailbox_irq
        self.mailbox_irq_seed = mailbox_irq
        self.irq_route = irq_route
        self.irq_route_seed = irq_route
        self._snapshot_owner = object()
        self.model_sleep_flag = model_sleep_flag
        self.trace_instructions = trace_instructions
        self.core.hook_add(UC_HOOK_CODE, self._instruction)
        self.core.hook_add(UC_HOOK_MEM_INVALID, self._invalid)
        self.core.hook_add(
            UC_HOOK_MEM_WRITE, self._ram_write, begin=SRAM, end=SRAM + self.ram_size - 1
        )
        modeled = [READY_TO_SLEEP] if model_sleep_flag else []
        if mailbox_irq is not None:
            modeled.append(MAILBOX_CONFIG)
        if irq_route is not None:
            modeled.append(IRQ_ROUTE_MASK)
        if self.vtor is not None:
            modeled.append(VTOR)
        for base in sorted({address // page * page for address in modeled}):
            self.core.mmio_map(
                base, page, self._read_mmio, base, self._write_mmio, base
            )

    def registers(self):
        names = ("r0", "r1", "r2", "r3", "r4", "sp", "lr", "pc", "xpsr")
        return {
            name: hex(self.core.reg_read(getattr(arm, f"UC_ARM_REG_{name.upper()}")))
            for name in names
        }

    def read_ram(self, address: int, size: int) -> bytes:
        if not (0 < size <= 256 and SRAM <= address <= SRAM + self.ram_size - size):
            raise ValueError(
                "RAM inspection must be within the mapped 256-byte window limit"
            )
        return bytes(self.core.mem_read(address, size))

    def _instruction(self, uc, pc, size, _context):
        self.pc = pc
        if pc == self.breakpoint:
            self.pause_reason = "breakpoint"
            uc.emu_stop()
            return
        self.instructions += 1
        if self.trace_instructions and len(self.timeline) < 1024:
            self.timeline.append(
                {
                    "kind": "instruction_entered",
                    "instruction": self.instructions,
                    "pc": hex(pc),
                    "size": size,
                    "lr": hex(uc.reg_read(arm.UC_ARM_REG_LR)),
                    "sp": hex(uc.reg_read(arm.UC_ARM_REG_SP)),
                }
            )

    def _ram_write(self, _uc, _kind, address, size, _value, _context):
        if len(self.timeline) < 1024:
            self.timeline.append(
                {
                    "kind": "ram_write",
                    "instruction": self.instructions,
                    "address": hex(address),
                    "size": size,
                }
            )

    def _stop_access(self, access, addr, size, value=None, *, status=None):
        self.fault = {
            "access": access,
            "address": hex(addr),
            "size": size,
            "pc": hex(self.pc),
        }
        if addr in SYMBOLS:
            self.fault["symbol"] = SYMBOLS[addr]
        if value is not None:
            self.fault["value"] = hex(value)
        if status:
            self.fault["reason"] = status

    def _invalid(self, _uc, access, addr, size, value, _context):
        self._stop_access(
            access, addr, size, value if access == UC_MEM_WRITE_UNMAPPED else None
        )
        return False

    def _record_mmio(self, kind, address, value):
        self.timeline.append(
            {
                "kind": kind,
                "instruction": self.instructions,
                "address": hex(address),
                "value": hex(value),
                "symbol": SYMBOLS[address],
            }
        )
        if self.watchpoint == address:
            self.pause_reason = "mmio_watchpoint"

    def _read_mmio(self, uc, offset, size, base):
        address = base + offset
        if address == MAILBOX_CONFIG and size == 4 and self.mailbox_irq is not None:
            self._record_mmio("modeled_mmio_read", address, self.mailbox_irq)
            return self.mailbox_irq
        if address == IRQ_ROUTE_MASK and size == 4 and self.irq_route is not None:
            self._record_mmio("modeled_mmio_read", address, self.irq_route)
            return self.irq_route
        if address == VTOR and size == 4 and self.vtor is not None:
            self._record_mmio("modeled_mmio_read", address, self.vtor)
            return self.vtor
        if address == CPACR and size == 4 and self.cpacr is not None:
            self._record_mmio("modeled_mmio_read", address, self.cpacr)
            return self.cpacr
        self._stop_access("read", address, size, status="unmodeled_read")
        uc.emu_stop()
        # The callback needs an integer return. resume() rolls back a stopped read.
        return 0

    def _write_mmio(self, uc, offset, size, value, base):
        address = base + offset
        if (address, size, value) == (READY_TO_SLEEP, 4, 0):
            self.ready_to_sleep = False
        elif (
            address == MAILBOX_CONFIG
            and size == 4
            and value <= 3
            and self.mailbox_irq is not None
        ):
            self.mailbox_irq = value
        elif (
            address == IRQ_ROUTE_MASK
            and size == 4
            and self.irq_route is not None
            and value <= 7
        ):
            self.irq_route = value
        elif (
            address == VECTOR_MIRROR
            and size == 4
            and self.vtor
            and value == self.vtor >> 8
        ):
            self.vector_mirror = value
        elif (
            address == CPACR
            and size == 4
            and self.cpacr is not None
            and value in (0, FPU_ACCESS)
        ):
            # Register access only. No FPU instruction behaviour is modelled here.
            self.cpacr = value
        else:
            self._stop_access("write", address, size, value, status="unmodeled_write")
            uc.emu_stop()
            return
        self._record_mmio("modeled_mmio_write", address, value)

    def peripherals(self):
        return {
            "APPUC_RTGTS_SW": self.ready_to_sleep,
            "ESEC_MB_CONFIGURATION": self.mailbox_irq,
            "ESEC_MB_CONFIGURATION_input_assumption": self.mailbox_irq_seed,
            "INT_CTRL_MAILBOX_IRQ_ROUTE": self.irq_route,
            "INT_CTRL_MAILBOX_IRQ_ROUTE_input_assumption": self.irq_route_seed,
            "SCB_VTOR": self.vtor,
            "SCB_CPACR": self.cpacr,
            "reset_profile": self.reset_profile,
            "APPUC_VECTOR_TABLE_OFFSET": self.vector_mirror,
            "interrupts": "unsupported",
            "timers": "unsupported",
        }

    def snapshot(self):
        """Capture supported state in process, including debugger stop controls."""
        return {
            "owner": self._snapshot_owner,
            "context": self.core.context_save(),
            "ram": bytes(self.core.mem_read(SRAM, self.ram_size)),
            "timeline": copy.deepcopy(self.timeline),
            "registers": self.registers(),
            "state": {
                key: copy.deepcopy(getattr(self, key))
                for key in (
                    "instructions",
                    "ready_to_sleep",
                    "mailbox_irq",
                    "irq_route",
                    "vector_mirror",
                    "cpacr",
                    "pc",
                    "fault",
                    "pause_reason",
                    "breakpoint",
                    "watchpoint",
                )
            },
        }

    def snapshot_difference(self, snapshot):
        if snapshot.get("owner") is not self._snapshot_owner:
            raise ValueError("Snapshot belongs to another emulation instance")
        return {
            "register_changes": {
                name: [snapshot["registers"][name], value]
                for name, value in self.registers().items()
                if value != snapshot["registers"][name]
            },
            "changed_ram_bytes": sum(
                old != new
                for old, new in zip(
                    snapshot["ram"],
                    self.core.mem_read(SRAM, self.ram_size),
                    strict=True,
                )
            ),
            "peripheral_changes": {
                key: [snapshot["state"][key], getattr(self, key)]
                for key in (
                    "ready_to_sleep",
                    "mailbox_irq",
                    "irq_route",
                    "vector_mirror",
                    "cpacr",
                )
                if snapshot["state"][key] != getattr(self, key)
            },
        }

    def restore(self, snapshot):
        if snapshot.get("owner") is not self._snapshot_owner:
            raise ValueError("Snapshot belongs to another emulation instance")
        self.core.context_restore(snapshot["context"])
        self.core.mem_write(SRAM, snapshot["ram"])
        self.timeline = copy.deepcopy(snapshot["timeline"])
        for key, value in snapshot["state"].items():
            setattr(self, key, copy.deepcopy(value))

    def resume(self, count: int = LIMIT) -> dict:
        if not 1 <= count <= LIMIT:
            raise ValueError("invalid instruction budget")
        self.fault = None
        self.pause_reason = None
        started = perf_counter_ns()
        try:
            if self.model_sleep_flag:
                # Single-step this bounded mode so a stopped MMIO callback
                # cannot leak its placeholder read into an output register.
                for _ in range(count):
                    previous = self.core.context_save()
                    self.core.emu_start(
                        self.core.reg_read(arm.UC_ARM_REG_PC) | 1,
                        0,
                        timeout=100_000,
                        count=1,
                    )
                    if self.fault:
                        self.core.context_restore(previous)
                    if self.fault or self.pause_reason:
                        break
            else:
                self.core.emu_start(
                    self.core.reg_read(arm.UC_ARM_REG_PC) | 1,
                    0,
                    timeout=1_000_000,
                    count=count,
                )
        except UcError as error:
            return {
                "status": "unmodeled_access" if self.fault else "cpu_error",
                "error": error.errno,
                "host_elapsed_ns": perf_counter_ns() - started,
            }
        return {
            "status": "unmodeled_access"
            if self.fault
            else self.pause_reason or "instruction_limit",
            "host_elapsed_ns": perf_counter_ns() - started,
        }

    def describe_fault(self):
        if self.fault is None:
            return None
        pc = int(self.fault["pc"], 16)
        decoded = (
            next(
                self.disassembler.disasm(
                    self.image[pc - BASE : pc - BASE + 4], pc, count=1
                ),
                None,
            )
            if BASE <= pc < BASE + len(self.image)
            else None
        )
        return {
            **self.fault,
            "instruction": None
            if decoded is None
            else f"{decoded.mnemonic} {decoded.op_str}",
            "registers": self.registers(),
            "call_context": "reset_entry"
            if self.instructions <= 7
            else "unwound_stack_unavailable",
        }


def load_debug_plan(path):
    if path.stat().st_size > 32_768:
        raise ValueError("Debugger plan exceeds 32 KiB")
    plan = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.get("schema") != DEBUG_PLAN:
        raise ValueError("Unsupported debugger plan schema")
    commands = plan.get("commands")
    if not isinstance(commands, list) or not 1 <= len(commands) <= 64:
        raise ValueError("Debugger plan needs 1–64 commands")
    return commands


def execute_plan(probe, commands):
    if not isinstance(commands, list) or not 1 <= len(commands) <= 64:
        raise ValueError("Debugger plan needs 1–64 commands")
    shapes = {
        "backup": {"name"},
        "restore": {"name"},
        "diff": {"name"},
        "step": {"count"},
        "breakpoint": {"address"},
        "watchpoint": {"address"},
        "inspect": set(),
    }
    for command in commands:
        if not isinstance(command, dict) or type(command.get("op")) is not str:
            raise ValueError("Invalid debugger command")
        fields = shapes.get(command["op"])
        if fields is None or command.keys() != fields | {"op"}:
            raise ValueError("Unsupported debugger command or fields")
        if "name" in command and (
            type(command["name"]) is not str
            or not command["name"].isidentifier()
            or len(command["name"]) > 32
        ):
            raise ValueError("Invalid local snapshot name")
        if "count" in command and (
            type(command["count"]) is not int or command["count"] < 1
        ):
            raise ValueError("Invalid step count")
        if (
            "address" in command
            and command["address"] is not None
            and (
                type(command["address"]) is not int
                or not 0 <= command["address"] < 2**32
            )
        ):
            raise ValueError("Invalid debugger address")
    if sum(command.get("count", 0) for command in commands) > LIMIT:
        raise ValueError("Total debugger step budget exceeded")
    if sum(command["op"] == "backup" for command in commands) > 8:
        raise ValueError("At most eight snapshots per debug plan")

    snapshots = {}
    results = []
    for command in commands:
        op = command["op"]
        row = {"op": op}
        if op == "step":
            row.update(probe.resume(command["count"]))
            row.pop("host_elapsed_ns")
            row["fault"] = probe.describe_fault()
        elif op == "backup":
            name = command["name"]
            if name in snapshots:
                raise ValueError(f"Snapshot already exists: {name}")
            snapshots[name] = probe.snapshot()
        elif op in {"restore", "diff"}:
            name = command["name"]
            if name not in snapshots:
                raise ValueError(f"Unknown snapshot: {name}")
            if op == "restore":
                probe.restore(snapshots[name])
            else:
                row["difference"] = probe.snapshot_difference(snapshots[name])
        elif op in {"breakpoint", "watchpoint"}:
            setattr(probe, op, command["address"])
        else:
            row.update(registers=probe.registers(), peripherals=probe.peripherals())
        row["instructions_entered"] = probe.instructions
        results.append(row)
    return results


def checkpoint(
    image_path: Path,
    expected_digest: str,
    *,
    model_sleep_flag=False,
    debug=False,
    mailbox_irq=None,
    irq_route=None,
    reset_profile=None,
    model_cpacr=False,
    commands=None,
) -> dict:
    image = image_path.read_bytes()
    if hashlib.sha256(image).hexdigest() != expected_digest:
        raise ValueError(
            "firmware digest does not match the supplied research identity"
        )
    probe = ResetProbe(
        image,
        model_sleep_flag=model_sleep_flag,
        trace_instructions=debug,
        mailbox_irq=mailbox_irq,
        irq_route=irq_route,
        reset_profile=reset_profile,
        model_cpacr=model_cpacr,
    )
    if commands is not None:
        return {
            "schema": "bilresa-reset-debug-session/1",
            "hardware_claim": "none",
            "image_sha256": expected_digest,
            "model_config": {
                "sleep_flag": model_sleep_flag,
                "mailbox_irq_seed": mailbox_irq,
                "irq_route_seed": irq_route,
                "reset_profile": reset_profile,
                "cpacr_model": model_cpacr,
            },
            "commands": commands,
            "results": execute_plan(probe, commands),
            "timeline": probe.timeline,
            "first_invalid_access": probe.describe_fault(),
            "peripherals": probe.peripherals(),
        }
    outcome = probe.resume()
    if not debug:
        outcome.pop("host_elapsed_ns")
    fault = probe.describe_fault() if debug else probe.fault
    if fault and not debug:
        fault = {name: fault[name] for name in ("access", "address", "size", "pc")}
    report = {
        "schema": "bilresa-app-reset-checkpoint/2"
        if model_sleep_flag or debug
        else "bilresa-app-reset-checkpoint/1",
        "scope": "application_vector_with_assumed_zeroed_sram",
        "hardware_claim": "none",
        "image_sha256": expected_digest,
        "instructions_entered": probe.instructions,
        "reset": hex(probe.reset),
        "initial_sp": hex(probe.sp),
        "first_invalid_access": fault,
        **outcome,
    }
    if debug or model_sleep_flag:
        report["modeled_peripherals"] = (
            ["APPUC_RTGTS_SW.clear"] if model_sleep_flag else []
        )
        report["timeline"] = probe.timeline
    if mailbox_irq is not None:
        report["modeled_peripherals"].append("ESEC_MB_CONFIGURATION.irq_bits")
        report["peripherals"] = probe.peripherals()
    if irq_route is not None:
        report["modeled_peripherals"].append("INT_CTRL_MAILBOX_IRQ_ROUTE.bits")
    if reset_profile is not None:
        report["modeled_peripherals"].append("SCB_VTOR.sdk_profile")
    if model_cpacr:
        report["modeled_peripherals"].append("SCB_CPACR.documented_fpu_access")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--model-sleep-flag", action="store_true")
    parser.add_argument(
        "--mailbox-irq",
        type=int,
        choices=range(4),
        help="assumed initial IRQ-enable bits, never read from hardware",
    )
    parser.add_argument(
        "--irq-route",
        type=int,
        choices=range(8),
        help="explicit route-bit experiment input, with no known POR default",
    )
    parser.add_argument("--reset-profile", choices=RESET_PROFILES)
    parser.add_argument("--model-cpacr", action="store_true")
    parser.add_argument(
        "--plan", type=Path, help="execute a bounded local debugger plan"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="local register and instruction diagnostics",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            checkpoint(
                args.image,
                args.sha256,
                model_sleep_flag=args.model_sleep_flag,
                debug=args.debug,
                mailbox_irq=args.mailbox_irq,
                irq_route=args.irq_route,
                reset_profile=args.reset_profile,
                model_cpacr=args.model_cpacr,
                commands=load_debug_plan(args.plan) if args.plan else None,
            )
        )
    )
