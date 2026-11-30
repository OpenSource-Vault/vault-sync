import pathlib
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from publish import publish

class PublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.source, self.target = root / 'source.git', root / 'target.git'
        for path in (self.source, self.target):
            self.git('init', '--bare', '-b', 'main', path)
        self.first = self.commit()
        self.git('-C', self.source, 'update-ref', 'refs/heads/main', self.first)
        self.git('-C', self.source, 'update-ref', 'refs/heads/old', self.first)
        self.git('-C', self.source, 'update-ref', 'refs/tags/v1', self.first)
        publish(self.source, str(self.target))
    def git(self, *args, stdin=None):
        return subprocess.check_output(['git', *map(str,args)], input=stdin, text=True).strip()
    def commit(self, parent=None):
        tree = self.git('-C', self.source, 'mktree', stdin='')
        args = ['-C', self.source, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit-tree', tree, '-m', 'next' if parent else 'initial']
        if parent: args += ['-p', parent]
        return self.git(*args)
    def refs(self):
        return self.git('-C', self.target, 'show-ref')
    def test_deleted_refs_preserved(self):
        self.git('-C', self.source, 'update-ref', '-d', 'refs/heads/old')
        self.git('-C', self.source, 'update-ref', '-d', 'refs/tags/v1')
        next_commit = self.commit(self.first)
        self.git('-C', self.source, 'update-ref', 'refs/heads/main', next_commit)
        publish(self.source, str(self.target))
        self.assertIn(self.first + ' refs/heads/old', self.refs())
        self.assertIn(self.first + ' refs/tags/v1', self.refs())
        self.assertIn(next_commit + ' refs/heads/main', self.refs())
    def test_rewritten_tag_rejects_entire_push(self):
        before = self.refs()
        next_commit = self.commit(self.first)
        self.git('-C', self.source, 'update-ref', 'refs/heads/main', next_commit)
        self.git('-C', self.source, 'update-ref', 'refs/tags/v1', next_commit)
        with self.assertRaises(subprocess.CalledProcessError):
            publish(self.source, str(self.target))
        self.assertEqual(before, self.refs())

if __name__ == '__main__':
    unittest.main()
