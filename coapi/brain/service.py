"""Authenticated loopback service. No native launch, model, training or trust endpoint."""
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import time
import sqlite3

from .contracts import MAX_REQUEST, BrainError, advisory, canonical, digest, loads, object_keys, require
from .diagnosis import diagnose
from .experiment_ranker import rank
from .features import prioritize_tests
from .ingest import import_bundle
from .retrieval import search
from .store import Store
from .consultation import SCHEMAS, binding, registry_digest
from .api_admission import ApiUnavailable, api_window


def make_server(root, *, mode, query_token, import_token, registry=(), port=17861, audit=None, deployment_sha=None):
    require(isinstance(query_token, str) and len(query_token) >= 32 and isinstance(import_token, str)
            and len(import_token) >= 32 and query_token.isascii() and import_token.isascii()
            and not hmac.compare_digest(query_token, import_token), "AUTH_CONFIG")
    require(mode == "SYNTHETIC" or callable(audit), "AUDIT_SINK_REQUIRED")
    require(type(port) is int and 0 <= port <= 65535, "API_PORT")
    from .contracts import sha
    if deployment_sha is None:
        require(mode == "SYNTHETIC", "DEPLOYMENT_IDENTITY_REQUIRED")
        deployment_sha = digest("synthetic-service-test-only")
    sha(deployment_sha)
    # Validate identity before binding or reporting readiness; never auto-create.
    with Store(root, mode=mode, read_only=True): pass
    log = audit or (lambda record: None)
    registry = frozenset(registry)
    expected = dict(deploymentSha256=deployment_sha, dataMode=mode, registrySha256=registry_digest(registry))

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"
        server_version = "COAPIBrain/0.1"
        sys_version = ""

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *args): pass

        def answer(self, code, result):
            raw = canonical(result).encode()
            if len(raw) > MAX_REQUEST:
                code, raw = 500, b'{"error":"RESPONSE_BOUND"}'
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def authorized(self):
            header = self.headers.get("Authorization", "")
            expected = import_token if self.path == "/v1/imports" else query_token
            return hmac.compare_digest(header.encode(), ("Bearer " + expected).encode())

        def bind(self, result, operation, request):
            return dict(result, binding=binding(expected, operation, request,
                        self.headers.get("X-COAPI-Request-Nonce", "0"*32)))

        def do_GET(self):
            started = time.monotonic(); outcome = "REJECTED"
            try:
                if not self.authorized(): return self.answer(401, {"error": "UNAUTHORIZED"})
                if self.path != "/v1/status": return self.answer(404, {"error": "ROUTE_UNKNOWN"})
                outcome = "OK"
                self.answer(200, self.bind(advisory("coapi.brain-status/v1", status="READY", mode=mode,
                            inferenceEnabled=False, trainingEnabled=False, integrationEnabled=False), "status", {}))
            except BrainError:
                self.answer(400, {"error": "REQUEST_INVALID"})
            finally:
                log(dict(operation="/v1/status" if self.path == "/v1/status" else "UNKNOWN",
                         requestSha256=None, outcome=outcome, elapsedSeconds=round(time.monotonic() - started, 6)))

        def do_POST(self):
            started = time.monotonic(); request_sha = None; outcome = "REJECTED"
            try:
                if not self.authorized(): return self.answer(401, {"error": "UNAUTHORIZED"})
                operation = self.path.removeprefix("/v1/")
                if self.path != "/v1/" + operation or operation not in set(SCHEMAS) - {"status"} | {"imports"}:
                    return self.answer(404, {"error": "ROUTE_UNKNOWN"})
                require(self.headers.get("Transfer-Encoding") is None, "TRANSFER_ENCODING_REJECTED")
                sizes = self.headers.get_all("Content-Length", [])
                require(len(sizes) == 1 and sizes[0].isdigit(), "CONTENT_LENGTH_REQUIRED")
                size = int(sizes[0]); require(0 < size <= MAX_REQUEST, "REQUEST_BOUND")
                require(self.headers.get("Content-Type", "").split(";")[0] == "application/json", "CONTENT_TYPE")
                raw = self.rfile.read(size); require(len(raw) == size, "REQUEST_TRUNCATED")
                request = loads(raw); request_sha = digest(request)
                binding(expected, operation, request, self.headers.get("X-COAPI-Request-Nonce", "0"*32))
                with api_window(mode, root) as budget:
                    with Store(root, mode=mode, read_only=operation != "imports", budget=budget) as store:
                        if operation != "imports": store.db.execute("BEGIN")
                        try:
                            if operation == "cases/search": result = search(store, request)
                            elif operation == "diagnoses": result = diagnose(store, request, registry)
                            elif operation == "experiments/rank": result = rank(request, registry)
                            elif operation == "imports": result = advisory("coapi.brain-import/v1", **import_bundle(store, request))
                            elif operation == "evidence/read":
                                from .provenance import read_evidence
                                result = read_evidence(store, request)
                            elif operation == "performance/compare":
                                from .performance import compare_performance
                                result = compare_performance(request)
                            elif operation == "regressions/prioritize":
                                object_keys(request, ("mandatory", "optional", "scores"))
                                result = prioritize_tests(**request)
                            budget.check()
                            result = self.bind(result, operation, request)
                        finally:
                            if store.db.in_transaction: store.db.rollback()
                outcome = "OK"; self.answer(200, result)
            except (ApiUnavailable, sqlite3.OperationalError):
                self.answer(503, {"error": "BRAIN_UNAVAILABLE"})
            except (BrainError, ValueError, TypeError, KeyError) as exc:
                self.answer(400, {"error": str(exc) if isinstance(exc, BrainError) else "REQUEST_INVALID"})
            except Exception:
                self.answer(503, {"error": "BRAIN_UNAVAILABLE"})
            finally:
                log(dict(operation=self.path if self.path in {"/v1/cases/search", "/v1/diagnoses", "/v1/experiments/rank", "/v1/imports", "/v1/regressions/prioritize", "/v1/evidence/read", "/v1/performance/compare"} else "UNKNOWN",
                         requestSha256=request_sha, outcome=outcome, elapsedSeconds=round(time.monotonic() - started, 6)))

    server = HTTPServer(("127.0.0.1", port), Handler)
    server.brain_binding = expected
    return server
