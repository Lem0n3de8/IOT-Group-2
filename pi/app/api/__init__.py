"""API layer: FastAPI routes for Comm. E. The contract is ``pi/openapi.yaml`` (tests/test_contract.py).

Belongs here: parse and validate the request, call one service, shape the response, map errors to the
``{code, message}`` body. Nothing else.
Must not be here: business rules, SQL, scoring, repositories. Import services and domain types only.
"""
