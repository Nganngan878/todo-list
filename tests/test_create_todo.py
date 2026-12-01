"""
Test CRUD cho Task API
Dùng SQLite in-memory để test, không ảnh hưởng database PostgreSQL thật.
"""
import os
from datetime import timedelta
# Đặt biến môi trường TRƯỚC khi import app
os.environ["DATABASE_URL"] = "sqlite:///./test_todo.db"

import unittest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_admin
from app.database.todo import Base, get_db
from app.main import app
from app.core.security import create_access_token, hash_password
from app.models.todo import User, UserRole

# Tạo database SQLite riêng cho test
TEST_DATABASE_URL = "sqlite://"
engine_test = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_test)


# Override get_db để test dùng SQLite thay vì PostgreSQL
def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


def create_authenticated_client():
    client = TestClient(app)
    db = TestSessionLocal()
    user = db.query(User).filter_by(username="testuser").first()
    if user is None:
        user = User(
            username="testuser",
            email="test@example.com",
            password_hash=hash_password("StrongTestPassword123"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    user_id = user.id
    db.close()

    response = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "StrongTestPassword123"},
    )
    assert response.status_code == 200
    client.headers.update(
        {"Authorization": f"Bearer {response.json()['access_token']}"}
    )
    return client, user_id


class TestCreateTask(unittest.TestCase):
    """Test chức năng TẠO task (POST /todos/)"""

    @classmethod
    def setUpClass(cls):
        # Tạo tất cả bảng trong SQLite test
        Base.metadata.create_all(bind=engine_test)

    def setUp(self):
        self.client, self.user_id = create_authenticated_client()

    def test_create_task_success(self):
        """Test tạo task thành công"""
        payload = {
            "title": "Học FastAPI",
            "description": "Viết API CRUD",
            "status": "pending",
            "priority": "high",
        }
        response = self.client.post("/todos/", json=payload)

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["title"], "Học FastAPI")
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["priority"], "high")
        self.assertEqual(data["user_id"], self.user_id)
        self.assertIn("id", data)
        self.assertFalse(data["is_deleted"])

    def test_create_task_missing_title(self):
        """Test tạo task thiếu title -> phải trả lỗi 422"""
        payload = {
            "description": "Thiếu title",
        }
        response = self.client.post("/todos/", json=payload)
        self.assertEqual(response.status_code, 422)

    def test_create_task_default_values(self):
        """Test tạo task với giá trị mặc định (status=pending, priority=medium)"""
        payload = {
            "title": "Task mặc định",
        }
        response = self.client.post("/todos/", json=payload)

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["priority"], "medium")


class TestDeleteTask(unittest.TestCase):
    """Test chức năng XÓA task (DELETE /todos/{task_id})"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine_test)

    def setUp(self):
        self.client, self.user_id = create_authenticated_client()

    def test_delete_task_success(self):
        """Test xóa task thành công"""
        # Tạo task trước
        create_resp = self.client.post("/todos/", json={
            "title": "Task sẽ bị xóa",
        })
        task_id = create_resp.json()["id"]

        # Xóa task
        response = self.client.delete(f"/todos/{task_id}")
        self.assertEqual(response.status_code, 204)

    def test_delete_task_not_found(self):
        """Test xóa task không tồn tại -> lỗi 404"""
        response = self.client.delete("/todos/999999")
        self.assertEqual(response.status_code, 404)


class TestUpdateTask(unittest.TestCase):
    """Test chức năng CẬP NHẬT task (PATCH /todos/{task_id}/status)"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine_test)

    def setUp(self):
        self.client, self.user_id = create_authenticated_client()

    def test_update_status_to_completed(self):
        """Test chuyển trạng thái sang completed"""
        # Tạo task
        create_resp = self.client.post("/todos/", json={
            "title": "Task sẽ hoàn thành",
        })
        task_id = create_resp.json()["id"]

        # Cập nhật trạng thái
        response = self.client.patch(
            f"/todos/{task_id}/status",
            json={"status": "completed"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "completed")
        self.assertIsNotNone(data["completed_at"])


class TestRegisterUser(unittest.TestCase):
    """Test chức năng ĐĂNG KÝ (POST /auth/register)"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine_test)

    def setUp(self):
        self.client, _ = create_authenticated_client()

    def test_register_duplicate_email(self):
        """Test đăng ký email đã tồn tại -> lỗi 400"""
        response = self.client.post("/auth/register", json={
            "username": "duplicate",
            "email": "test@example.com",
            "password": "StrongTestPassword123",
        })
        self.assertEqual(response.status_code, 400)

    def test_registration_returns_public_user_with_user_role(self):
        response = self.client.post(
            "/auth/register",
            json={
                "username": "publicuser",
                "email": "publicuser@example.com",
                "password": "StrongPassword123",
            },
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["role"], UserRole.USER.value)
        self.assertNotIn("password_hash", data)
        self.assertNotIn("password", data)

    def test_login_and_profile(self):
        self.client.post(
            "/auth/register",
            json={
                "username": "profileuser",
                "email": "profileuser@example.com",
                "password": "StrongPassword123",
            },
        )
        login = self.client.post(
            "/auth/login",
            json={
                "email": "profileuser@example.com",
                "password": "StrongPassword123",
            },
        )

        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["token_type"], "bearer")
        self.client.headers["Authorization"] = (
            f"Bearer {login.json()['access_token']}"
        )
        profile = self.client.get("/auth/me")

        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["email"], "profileuser@example.com")
        self.assertNotIn("password_hash", profile.json())

    def test_oauth_form_token_endpoint(self):
        self.client.post(
            "/auth/register",
            json={
                "username": "formuser",
                "email": "formuser@example.com",
                "password": "StrongPassword123",
            },
        )
        response = self.client.post(
            "/auth/token",
            data={"username": "formuser", "password": "StrongPassword123"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["access_token"])

    def test_profile_rejects_missing_or_invalid_token(self):
        unauthenticated_client = TestClient(app)

        self.assertEqual(unauthenticated_client.get("/auth/me").status_code, 401)
        self.assertEqual(
            unauthenticated_client.get(
                "/auth/me", headers={"Authorization": "Bearer invalid"}
            ).status_code,
            401,
        )

    def test_profile_rejects_expired_token(self):
        db = TestSessionLocal()
        user = db.query(User).filter_by(username="testuser").first()
        expired_token = create_access_token(
            user.id, expires_delta=timedelta(seconds=-1)
        )
        db.close()
        client = TestClient(app)

        response = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )

        self.assertEqual(response.status_code, 401)

    def test_todo_routes_require_authentication(self):
        unauthenticated_client = TestClient(app)

        response = unauthenticated_client.get("/todos/today")

        self.assertEqual(response.status_code, 401)

    def test_client_cannot_choose_task_owner(self):
        response = self.client.post(
            "/todos/",
            json={"user_id": 999, "title": "Spoofed owner"},
        )

        self.assertEqual(response.status_code, 422)

    def test_users_cannot_modify_another_users_task(self):
        owner_client, _ = create_authenticated_client()
        task_response = owner_client.post(
            "/todos/",
            json={"title": "Private task"},
        )
        task_id = task_response.json()["id"]

        self.client.post(
            "/auth/register",
            json={
                "username": "otheruser",
                "email": "otheruser@example.com",
                "password": "StrongPassword123",
            },
        )
        other_login = self.client.post(
            "/auth/login",
            json={
                "email": "otheruser@example.com",
                "password": "StrongPassword123",
            },
        )
        self.client.headers["Authorization"] = (
            f"Bearer {other_login.json()['access_token']}"
        )

        update = self.client.put(
            f"/todos/{task_id}",
            json={"title": "Try to take over"},
        )
        delete = self.client.delete(f"/todos/{task_id}")

        self.assertEqual(update.status_code, 404)
        self.assertEqual(delete.status_code, 404)

    def test_admin_dependency_rejects_non_admin(self):
        with self.assertRaises(HTTPException) as error:
            get_current_admin(User(role=UserRole.USER.value))

        self.assertEqual(error.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
