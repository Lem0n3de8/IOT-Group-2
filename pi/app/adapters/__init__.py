"""Adapters: implementations of ports.

Belongs here: the simulator (works today, no hardware) and later the real transports chosen in decisions #1 and
#2 (for example MQTT, HTTP clients). One module per transport.
Must not be here: business rules or storage. Depend on ``app.ports`` and ``app.domain`` only, so a transport can
be swapped without touching services.
"""
