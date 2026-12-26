from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'deploy/server'))
from discovery_proxy import candidate


class Routing(unittest.TestCase):
    def test_existing_restrictions_and_private_shell(self):
        new = (ROOT / 'deploy/server/runtime/site.cfg').read_text()
        start = new.index('        # Public routes')
        base = new[:start] + "        location / { try_files $uri /index.html; }\n    }\n}\n"
        base = base.replace('        location /api/v1/', '        location = /api/v1/admin/pilot { limit_except GET { deny all; } }\n        location /api/v1/')
        result = candidate(base)
        self.assertIn('limit_except GET', result)
        self.assertIn('try_files /app.html =404;', result)
        self.assertIn('try_files $uri =404;', result)
        self.assertNotIn('$uri /index.html', result)
        self.assertEqual(candidate(result), result)
        for change in ['limit_except GET', 'return 421;', 'server_name hellofor.me;', 'try_files $uri']:
            with self.assertRaises(ValueError):
                candidate(base.replace(change, 'changed'))


if __name__ == '__main__':
    unittest.main()