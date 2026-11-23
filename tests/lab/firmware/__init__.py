"""Offline firmware profiles for the BILRESA Virtual Hardware Lab.

A profile is a pure, integer-tick state machine written from the behaviour that
the original firmware showed in an ARM emulation (see ``README.md``). Nothing
here imports the production integration: the profiles must stay an independent
source of events, or they could only ever agree with the code they test.
"""
