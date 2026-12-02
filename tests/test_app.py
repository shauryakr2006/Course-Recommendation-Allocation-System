import unittest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import auth
from app.main import app


class TestAuthAndRoutes(unittest.TestCase):
    def test_argon2_hash_and_verify(self):
        hashed = auth.hash_password("s3cr3t-pass")
        self.assertTrue(auth.verify_password(hashed, "s3cr3t-pass"))
        self.assertFalse(auth.verify_password(hashed, "wrong-pass"))

    def test_verify_csrf(self):
        user = {"csrf_token": "abc123"}
        auth.verify_csrf(user, "abc123")
        with self.assertRaises(HTTPException) as ctx:
            auth.verify_csrf(user, "bad")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_public_login_and_register_pages(self):
        client = TestClient(app)
        resp_login = client.get("/login")
        self.assertEqual(resp_login.status_code, 200)
        self.assertIn("Sign In", resp_login.text)

        resp_reg = client.get("/register")
        self.assertEqual(resp_reg.status_code, 200)
        self.assertIn("Student Self-Registration", resp_reg.text)

    def test_protected_routes_redirect_when_unauthenticated(self):
        client = TestClient(app)
        for path in ("/", "/student", "/teacher", "/god", "/api/me", "/api/teacher/dashboard", "/teacher/courses/1/roster"):
            resp = client.get(path, follow_redirects=False)
            self.assertEqual(resp.status_code, 303)
            self.assertEqual(resp.headers["location"], "/login")

    def test_er_diagram_static_asset(self):
        client = TestClient(app)
        resp = client.get("/static/er_diagram.png")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["content-type"], "image/png")


if __name__ == "__main__":
    unittest.main()
