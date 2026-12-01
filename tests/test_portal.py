"""
Comprehensive End-to-End Integration & Persistence Test Suite
for AI-Enabled ST Scholarship & Fellowship Management System (SIH 2026 ID: 26239).

Exercises all 13 required scenarios directly through the FastAPI/Starlette ASGI
application lifecycle with an isolated temporary SQLite database and upload directory.
"""

import asyncio
import http.cookies
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit


def _encode_multipart(
    field_name: str,
    field_value: str,
    file_field: str,
    filename: str,
    content_type: str,
    file_bytes: bytes,
):
    boundary = "----SIH2026Boundary7f9a3c"
    parts = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field_name}"\r\n\r\n'.encode(),
        field_value.encode("utf-8"),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {content_type}\r\n\r\n".encode(),
        file_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    return body, f"multipart/form-data; boundary={boundary}"


class ASGIClient:
    """Zero-dependency ASGI 3.0 client with cookie jar support."""

    def __init__(self, asgi_app):
        self.app = asgi_app
        self.cookies: dict[str, str] = {}

    def request(self, method: str, path: str, json_body=None, raw_body=None, content_type=None):
        return asyncio.run(self._async_request(method, path, json_body, raw_body, content_type))

    async def _async_request(self, method: str, path: str, json_body=None, raw_body=None, content_type=None):
        split = urlsplit(path)
        headers: list[tuple[bytes, bytes]] = [(b"host", b"testserver")]

        body_bytes = b""
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            headers.append((b"content-type", b"application/json"))
        elif raw_body is not None:
            body_bytes = raw_body
            if content_type:
                headers.append((b"content-type", content_type.encode("latin-1")))

        if self.cookies:
            cookie_str = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            headers.append((b"cookie", cookie_str.encode("latin-1")))

        headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": split.path,
            "raw_path": split.path.encode("utf-8"),
            "query_string": split.query.encode("utf-8"),
            "headers": headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }

        sent_body = False
        done_event = asyncio.Event()

        async def receive():
            nonlocal sent_body
            if not sent_body:
                sent_body = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            await done_event.wait()
            return {"type": "http.disconnect"}

        status_code = 500
        resp_headers: list[tuple[bytes, bytes]] = []
        resp_chunks: list[bytes] = []

        async def send(message):
            nonlocal status_code, resp_headers
            if message["type"] == "http.response.start":
                status_code = message["status"]
                resp_headers = message.get("headers", [])
            elif message["type"] == "http.response.body":
                resp_chunks.append(message.get("body", b""))

        try:
            await self.app(scope, receive, send)
        finally:
            done_event.set()

        # Update cookie jar
        resp_ct = ""
        for k, v in resp_headers:
            k_low = k.decode("latin-1").lower()
            v_str = v.decode("latin-1")
            if k_low == "set-cookie":
                c = http.cookies.SimpleCookie()
                c.load(v_str)
                for name, morsel in c.items():
                    if morsel["max-age"] == "0" or morsel.value == "":
                        self.cookies.pop(name, None)
                    else:
                        self.cookies[name] = morsel.value
            elif k_low == "content-type":
                resp_ct = v_str

        raw_out = b"".join(resp_chunks)
        if "application/json" in resp_ct:
            return status_code, json.loads(raw_out.decode("utf-8"))
        return status_code, raw_out


class ScholarshipPortalE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="sih_test_"))
        cls.db_path = cls.tmp_dir / "test_scholarship.db"
        cls.upload_dir = cls.tmp_dir / "uploads"
        cls.upload_dir.mkdir(parents=True, exist_ok=True)

        os.environ["DATABASE_URL"] = f"sqlite:///{cls.db_path.as_posix()}"
        os.environ["UPLOAD_DIR"] = str(cls.upload_dir)
        os.environ["GEMINI_API_KEY"] = ""
        os.environ["DEMO_ADMIN_EMAIL"] = "testadmin@tribalportal.demo.gov.in"
        os.environ["DEMO_ADMIN_PASSWORD"] = "TestAdmin#2026"
        os.environ["DEMO_STUDENT_EMAIL"] = ""
        os.environ["DEMO_STUDENT_PASSWORD"] = ""

        # Import after setting test environment variables
        import main  # noqa: WPS433
        from app.database import SessionLocal, init_db  # noqa: WPS433
        from app.seed import seed_database  # noqa: WPS433

        init_db()
        db = SessionLocal()
        try:
            seed_database(db)
        finally:
            db.close()

        cls.app = main.app

    @classmethod
    def tearDownClass(cls):
        try:
            from app.database import engine
            engine.dispose()
        except Exception:
            pass
        shutil.rmtree(cls.tmp_dir, ignore_errors=True)

    def test_01_all_frontend_pages_served(self):
        client = ASGIClient(self.app)
        pages = [
            "/",
            "/register",
            "/login",
            "/dashboard",
            "/profile",
            "/scholarships",
            "/scholarship-details",
            "/recommendations",
            "/apply",
            "/tracking",
            "/assistant",
            "/admin",
            "/admin-applications",
        ]
        for p in pages:
            code, body = client.request("GET", p)
            self.assertEqual(code, 200, f"Page {p} failed with {code}")
            self.assertIn(b"Tribal Scholar AI Portal", body)

    def test_02_full_student_and_admin_workflow(self):
        student = ASGIClient(self.app)
        anon = ASGIClient(self.app)
        admin = ASGIClient(self.app)

        # Health check
        code, health = anon.request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "OK")

        # 1. Student Registration
        reg_payload = {
            "full_name": "Kiran Oraon (Test)",
            "email": "kiran.test@example.edu.in",
            "password": "StrongPassword#123",
            "education_level": "Undergraduate",
            "state": "Jharkhand",
            "contact_number": "9000000099",
            "is_st_category": True,
        }
        code, body = student.request("POST", "/api/auth/register", json_body=reg_payload)
        self.assertEqual(code, 201, body)
        self.assertEqual(body["student"]["email"], "kiran.test@example.edu.in")

        # 4. Duplicate Email Prevention
        code, dup_body = anon.request("POST", "/api/auth/register", json_body=reg_payload)
        self.assertEqual(code, 400)
        self.assertIn("already exists", dup_body["detail"])

        # 3. Incorrect Login Handling
        code, _ = anon.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "kiran.test@example.edu.in", "password": "WrongPassword"},
        )
        self.assertEqual(code, 401)

        # 2. Student Login
        code, good_login = anon.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "kiran.test@example.edu.in", "password": "StrongPassword#123"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(good_login["role"], "student")

        # 5. Student Profile Updates
        code, prof = student.request(
            "PUT",
            "/api/student/profile",
            json_body={
                "full_name": "Kiran Oraon (Test)",
                "contact_number": "9000000099",
                "state": "Jharkhand",
                "district": "Gumla",
                "education_level": "Undergraduate",
                "institution": "NIT Jamshedpur (Demo)",
                "institution_type": "Premier / Top Class Institute (IIT/IIM/NIT/AIIMS)",
                "course": "B.Tech CSE",
                "academic_year": "2026-27",
                "academic_percentage": 84.5,
                "annual_family_income": 190000,
                "is_st_category": True,
                "is_pvtg": False,
                "gender": "Female",
                "hosteller_status": "Hosteller",
                "disability_status": False,
            },
        )
        self.assertEqual(code, 200, prof)
        self.assertTrue(prof["student"]["profile_completed"])

        # 6. Scholarship Listing & Filtering
        code, schemes_res = student.request("GET", "/api/scholarships?verified_only=true")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(schemes_res["total"], 5)
        post_matric = next(s for s in schemes_res["scholarships"] if s["code"] == "MOTA-POST-MATRIC")
        self.assertTrue(post_matric["is_verified_official"])

        # 7. AI Recommendations
        code, rec_res = student.request("GET", "/api/recommendations")
        self.assertEqual(code, 200)
        self.assertEqual(rec_res["engine_mode"], "verified_rule_engine_fallback")
        self.assertIn("official", rec_res["disclaimer"].lower())
        top_codes = [r["code"] for r in rec_res["recommendations"][:3]]
        self.assertIn("MOTA-POST-MATRIC", top_codes)

        # AI Chatbot Question
        code, chat_res = student.request(
            "POST",
            "/api/chatbot/ask",
            json_body={"question": "What is the income limit for Post-Matric ST Scholarship?"},
        )
        self.assertEqual(code, 200)
        self.assertIn("2.50 lakh", chat_res["answer"])

        # 8. Application Submission
        code, app_res = student.request(
            "POST",
            "/api/applications",
            json_body={
                "scholarship_id": post_matric["id"],
                "academic_year_applying": "2026-27",
                "institution_name": "NIT Jamshedpur (Demo)",
                "course_name": "B.Tech CSE",
                "previous_percentage": 84.5,
                "annual_family_income": 190000,
                "bank_account_last4": "4321",
                "statement_of_purpose": "Pursuing engineering degree.",
                "declaration_accepted": True,
                "submit_now": True,
            },
        )
        self.assertEqual(code, 201, app_res)
        app_id = app_res["application"]["id"]
        ref_no = app_res["application"]["reference_number"]
        self.assertEqual(app_res["application"]["status"], "Submitted")

        # Duplicate application for same scheme prevented
        code, _ = student.request(
            "POST",
            "/api/applications",
            json_body={
                "scholarship_id": post_matric["id"],
                "academic_year_applying": "2026-27",
                "institution_name": "NIT Jamshedpur (Demo)",
                "course_name": "B.Tech CSE",
                "declaration_accepted": True,
                "submit_now": True,
            },
        )
        self.assertEqual(code, 409)

        # 9. Document Uploads (valid PDF + reject invalid/fake PDF)
        fake_body, fake_ct = _encode_multipart(
            "document_type",
            "Scheduled Tribe (ST) Caste Certificate",
            "file",
            "malware.pdf",
            "application/pdf",
            b"NOT_A_REAL_PDF_MZ_HEADER",
        )
        code, _ = student.request(
            "POST",
            f"/api/applications/{app_id}/documents",
            raw_body=fake_body,
            content_type=fake_ct,
        )
        self.assertEqual(code, 400)

        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
        valid_body, valid_ct = _encode_multipart(
            "document_type",
            "Scheduled Tribe (ST) Caste Certificate",
            "file",
            "st_certificate.pdf",
            "application/pdf",
            pdf_bytes,
        )
        code, good_doc = student.request(
            "POST",
            f"/api/applications/{app_id}/documents",
            raw_body=valid_body,
            content_type=valid_ct,
        )
        self.assertEqual(code, 201, good_doc)
        doc_id = good_doc["document"]["id"]

        # Unauthenticated download blocked
        unauth = ASGIClient(self.app)
        code, _ = unauth.request("GET", f"/api/documents/{doc_id}/download")
        self.assertEqual(code, 401)

        # Owner download succeeds
        code, dl_bytes = student.request("GET", f"/api/documents/{doc_id}/download")
        self.assertEqual(code, 200)
        self.assertEqual(dl_bytes, pdf_bytes)

        # 10. Application Tracking
        code, track_res = student.request("GET", f"/api/applications/{app_id}")
        self.assertEqual(code, 200)
        self.assertEqual(track_res["application"]["reference_number"], ref_no)
        self.assertGreaterEqual(len(track_res["application"]["status_history"]), 2)
        self.assertGreater(len(track_res["application"]["missing_documents"]), 0)

        # 11. Admin Authorization (student forbidden)
        code, _ = student.request("GET", "/api/admin/stats")
        self.assertEqual(code, 403)

        # Admin Login
        code, adm_login = admin.request(
            "POST",
            "/api/auth/admin/login",
            json_body={
                "email": "testadmin@tribalportal.demo.gov.in",
                "password": "TestAdmin#2026",
            },
        )
        self.assertEqual(code, 200, adm_login)

        # Verify admin stats & document verification
        code, stats_res = admin.request("GET", "/api/admin/stats")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(stats_res["stats"]["total_applications"], 1)

        code, doc_ver = admin.request(
            "POST",
            f"/api/admin/documents/{doc_id}/verify",
            json_body={"verification_status": "Verified", "reviewer_remarks": "Valid format."},
        )
        self.assertEqual(code, 200)
        self.assertEqual(doc_ver["document"]["verification_status"], "Verified")

        # 12. Application Approval & Rejection
        code, dec_res = admin.request(
            "POST",
            f"/api/admin/applications/{app_id}/decision",
            json_body={
                "status": "Approved",
                "remarks": "Verified in hackathon test suite.",
            },
        )
        self.assertEqual(code, 200, dec_res)
        self.assertEqual(dec_res["application"]["status"], "Approved")

        top_class = next(s for s in schemes_res["scholarships"] if s["code"] == "MOTA-TOP-CLASS")
        code, app2_res = student.request(
            "POST",
            "/api/applications",
            json_body={
                "scholarship_id": top_class["id"],
                "academic_year_applying": "2026-27",
                "institution_name": "NIT Jamshedpur (Demo)",
                "course_name": "B.Tech CSE",
                "declaration_accepted": True,
                "submit_now": True,
            },
        )
        self.assertEqual(code, 201, app2_res)
        app2_id = app2_res["application"]["id"]

        code, rej_res = admin.request(
            "POST",
            f"/api/admin/applications/{app2_id}/decision",
            json_body={
                "status": "Rejected",
                "remarks": "Missing institute verification for test.",
            },
        )
        self.assertEqual(code, 200, rej_res)
        self.assertEqual(rej_res["application"]["status"], "Rejected")

        # Legacy /register compatibility endpoint
        code, legacy_res = anon.request(
            "POST",
            "/register",
            json_body={
                "name": "Legacy Test Student",
                "email": "legacy.student@example.edu.in",
                "password": "LegacyPassword#123",
                "education": "Undergraduate",
            },
        )
        self.assertEqual(code, 200, legacy_res)
        self.assertEqual(legacy_res["name"], "Legacy Test Student")

        # Verify student received notification
        code, dash_res = student.request("GET", "/api/student/dashboard")
        self.assertEqual(code, 200)
        self.assertTrue(any("Approved" in n["title"] for n in dash_res["notifications"]))

        # 13. Database Persistence Check directly on SQLite file
        conn = sqlite3.connect(str(self.db_path))
        try:
            row = conn.execute(
                "SELECT status, remarks FROM applications WHERE reference_number = ?",
                (ref_no,),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], "Approved")
            self.assertEqual(row[1], "Verified in hackathon test suite.")
        finally:
            conn.close()

    def test_03_realtime_event_bus(self):
        from app.services.realtime import event_bus

        async def _verify_bus():
            event_bus.bind_loop(asyncio.get_running_loop())
            stu_q = event_bus.subscribe("student", 999)
            adm_q = event_bus.subscribe("admin", 1)
            try:
                event_bus.publish(
                    "application_updated",
                    {"reference_number": "ST-2026-TEST", "status": "Approved"},
                    target_role="student",
                    student_id=999,
                )
                msg = await asyncio.wait_for(stu_q.get(), timeout=2.0)
                parsed = json.loads(msg)
                self.assertEqual(parsed["type"], "application_updated")
                self.assertEqual(parsed["data"]["status"], "Approved")
                self.assertTrue(adm_q.empty())
            finally:
                event_bus.unsubscribe("student", 999, stu_q)
                event_bus.unsubscribe("admin", 1, adm_q)

        asyncio.run(_verify_bus())


if __name__ == "__main__":
    unittest.main(verbosity=2)
