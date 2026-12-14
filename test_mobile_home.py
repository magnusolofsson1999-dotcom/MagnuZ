import tempfile,unittest
from pathlib import Path
from mobile_home import assemble,decorate,PAGES

class MobileTests(unittest.TestCase):
    def fixture(self,root):
        for name in PAGES:
            if name!="legacy.html":(root/name).write_text("<html><body>report</body></html>")
        for name in ("index.html","manifest.webmanifest","icon-192.png","icon-512.png","apple-touch-icon.png"):(root/name).write_text("original")
        (root/"sw.js").write_text("football-ai-pwa-free-v1")
        template=root/"template.html";template.write_text("".join('<a href="'+p+'">report</a>' for p in PAGES))
        return template
    def test_assemble(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);t=self.fixture(root);assemble(root,t)
            self.assertIn("original",(root/"legacy.html").read_text())
            self.assertIn("football-nav",(root/"legacy.html").read_text())
            self.assertEqual((root/"index.html").read_text(),t.read_text())
            self.assertIn("football-ai-pwa-free-v19",(root/"sw.js").read_text())
    def test_missing_report(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);t=self.fixture(root);(root/"shadow.html").unlink()
            with self.assertRaises(ValueError):assemble(root,t)
    def test_missing_link(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);t=self.fixture(root);t.write_text("<html></html>")
            with self.assertRaises(ValueError):assemble(root,t)
    def test_navigation_idempotent(self):
        s=decorate("<body></body>","team-explorer.html");self.assertEqual(decorate(s,"team-explorer.html"),s);self.assertIn('href="team-explorer.html" aria-current="page"',s)
if __name__=="__main__":unittest.main()
