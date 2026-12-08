from fastapi.routing import APIRoute

from backend.main import app

OPERATIONS = {
    "health",
    "list_claims",
    "get_claim",
    "get_policy",
    "get_customer",
    "get_policy_wording",
    "get_instructions",
    "list_handlers",
    "start_claim",
    "requeue_claim",
    "add_step",
    "list_steps",
    "approve_claim",
    "decline_claim",
    "refer_claim",
    "pay_claim",
    "sign_off_claim",
}


def operations():
    schema = app.openapi()
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            yield f"{method.upper()} {path}", operation, schema["components"]


def test_every_route_has_an_operation_id_and_a_one_line_docstring():
    routes = [route for route in app.routes if isinstance(route, APIRoute)]
    assert {route.operation_id for route in routes} == OPERATIONS
    for route in routes:
        assert route.operation_id == route.endpoint.__name__
        docstring = route.endpoint.__doc__ or ""
        assert docstring, route.path
        assert "\n" not in docstring.strip(), route.path


def test_every_operation_is_described_in_one_line():
    for name, operation, _ in operations():
        assert operation["operationId"] in OPERATIONS, name
        assert "\n" not in operation["description"], name


def test_no_operation_has_an_optional_input():
    for name, operation, components in operations():
        for parameter in operation.get("parameters", []):
            assert parameter["required"], f"{name} {parameter['name']}"
        body = operation.get("requestBody")
        if body is None:
            continue
        assert body["required"], name
        reference = body["content"]["application/json"]["schema"]["$ref"]
        model = components["schemas"][reference.rsplit("/", 1)[-1]]
        assert set(model["required"]) == set(model["properties"]), name
