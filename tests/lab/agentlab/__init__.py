"""BILRESA Agent Lab: drive virtual E2489/E2490 devices through the real integration.

One session object is the interface. Everything an agent does to it is appended to a
*recording*: a single declarative format with absolute times, so a run can be
replayed, compared and shrunk. Nothing here confirms how a physical device behaves:
the devices are firmware models (``firmware/``) and the delivery to the integration
is a model too, with its assumptions named in the recording and in every report.
"""
