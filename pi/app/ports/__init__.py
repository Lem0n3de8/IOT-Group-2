"""Ports: what the service needs from the outside world, as interfaces it owns.

Belongs here: ``Protocol`` classes and the small value types that cross the boundary.
Must not be here: any implementation, transport detail (MQTT, HTTP, serial) or storage.
Adapters in ``app.adapters`` implement them; swapping one never touches services or scoring.
"""
