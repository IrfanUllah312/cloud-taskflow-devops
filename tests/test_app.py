import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app


class TaskFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-only', 'DATABASE': self.path,
                               'ADMIN_PASSWORD': 'test-password-123', 'RELEASE': 'test-release'})
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def token(self):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            return session['csrf']

    def post(self, path, data=None):
        return self.client.post(path, data={**(data or {}), 'csrf': self.token()})

    def login(self):
        return self.post('/login', {'password': 'test-password-123'})

    def seed(self, title='Build CI pipeline'):
        self.login()
        self.post('/projects', {'name': 'Cloud Computing', 'description': 'DevOps lab'})
        return self.post('/tasks', {'title': title, 'owner': 'Irfan Ullah', 'project_id': '1', 'priority': 'High'})

    def test_health_includes_release(self):
        response = self.client.get('/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['status'], 'ok')
        self.assertEqual(response.json['version'], 'test-release')

    def test_login_is_required(self):
        for path in ['/', '/projects', '/tasks']:
            self.assertEqual(self.client.get(path).status_code, 302)

    def test_wrong_password_is_rejected(self):
        self.assertEqual(self.post('/login', {'password': 'incorrect'}).status_code, 401)

    def test_csrf_is_required(self):
        self.assertEqual(self.client.post('/login', data={'password':'test-password-123'}).status_code, 400)

    def test_login_and_logout(self):
        self.assertEqual(self.login().status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 200)
        self.post('/logout')
        self.assertEqual(self.client.get('/tasks').status_code, 302)

    def test_project_creation_and_duplicate_validation(self):
        self.login()
        self.assertEqual(self.post('/projects', {'name':'Azure','description':'Lab'}).status_code,302)
        self.assertIn(b'Azure',self.client.get('/projects').data)
        self.assertEqual(self.post('/projects', {'name':'Azure'}).status_code,400)
        self.assertEqual(self.post('/projects', {'name':' '}).status_code,400)

    def test_task_creation(self):
        self.assertEqual(self.seed().status_code, 302)
        page = self.client.get('/tasks').data
        self.assertIn(b'Build CI pipeline', page)
        self.assertIn(b'Irfan Ullah', page)

    def test_status_update_and_filter(self):
        self.seed()
        self.assertEqual(self.post('/tasks/1/status', {'status':'Done'}).status_code,302)
        self.assertIn(b'Build CI pipeline',self.client.get('/tasks?status=Done').data)
        self.assertNotIn(b'Build CI pipeline',self.client.get('/tasks?status=To+do').data)

    def test_invalid_task_fields_are_rejected(self):
        self.seed()
        self.assertEqual(self.post('/tasks',{'title':'T','owner':'I','project_id':'999'}).status_code,400)
        self.assertEqual(self.post('/tasks',{'title':'','owner':'I','project_id':'1'}).status_code,400)
        self.assertEqual(self.post('/tasks/1/status',{'status':'Unknown'}).status_code,400)
        self.assertEqual(self.client.get('/tasks?status=Unknown').status_code,400)

    def test_priority_filter_and_combined_status(self):
        self.seed('High priority release')
        self.post('/tasks',{'title':'Low priority note','owner':'Irfan Ullah','project_id':'1','priority':'Low'})
        self.post('/tasks/1/status',{'status':'Done'})
        page=self.client.get('/tasks?priority=High&status=Done')
        self.assertEqual(page.status_code,200)
        self.assertIn(b'High priority release',page.data)
        self.assertNotIn(b'Low priority note',page.data)
        self.assertNotIn(b'High priority release',self.client.get('/tasks?priority=High&status=To+do').data)
        self.assertEqual(self.client.get('/tasks?priority=Unknown').status_code,400)

    def test_missing_task_returns_404(self):
        self.login()
        self.assertEqual(self.post('/tasks/999/status',{'status':'Done'}).status_code,404)
        self.assertEqual(self.post('/tasks/999/delete').status_code,404)

    def test_task_deletion(self):
        self.seed()
        self.assertEqual(self.post('/tasks/1/delete').status_code,302)
        self.assertNotIn(b'Build CI pipeline',self.client.get('/tasks').data)

    def test_dashboard_counts(self):
        self.seed()
        self.post('/tasks/1/status',{'status':'In progress'})
        self.assertIn(b'Build CI pipeline',self.client.get('/').data)
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute('SELECT count(*) FROM tasks WHERE status=?',('In progress',)).fetchone()[0],1)

    def test_completion_summary(self):
        self.seed()
        self.post('/tasks/1/status', {'status':'Done'})
        self.assertIn(b'100% of tasks completed', self.client.get('/').data)

    def test_html_is_escaped(self):
        self.seed('<script>alert(1)</script>')
        page = self.client.get('/tasks').data
        self.assertIn(b'&lt;script&gt;',page)
        self.assertNotIn(b'<script>alert(1)</script>',page)

    def test_database_persists_across_app_restart(self):
        self.seed()
        second = create_app({'TESTING':True,'SECRET_KEY':'test','DATABASE':self.path,'ADMIN_PASSWORD':'test-password-123'})
        self.assertEqual(second.test_client().get('/health').status_code,200)
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute('SELECT count(*) FROM tasks').fetchone()[0],1)

    def test_security_headers(self):
        response = self.client.get('/login')
        self.assertEqual(response.headers['X-Frame-Options'],'DENY')
        self.assertIn("frame-ancestors 'none'",response.headers['Content-Security-Policy'])

    def test_failed_database_health_returns_503(self):
        with closing(sqlite3.connect(self.path)) as con:
            con.execute('DROP TABLE tasks')
            con.execute('DROP TABLE projects')
            con.commit()
        with self.assertLogs(self.app.logger, level='ERROR'):
            self.assertEqual(self.client.get('/health').status_code,503)

    def test_controlled_failure_demonstration(self):
        self.assertNotEqual(os.environ.get('DEMO_FAIL_TEST','0'),'1',
                            'Controlled demonstration: unset DEMO_FAIL_TEST to recover.')


if __name__ == '__main__':
    unittest.main()
