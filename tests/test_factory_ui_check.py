"""The browser check for UI drafts, with a real browser if there is one."""
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import factory_ui_check as check

PAGE='<!doctype html><meta charset="utf-8"><button onclick="document.body.append(\'gespeichert\')">Speichern</button>'


class UiCheckTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name);self.addCleanup(os.chdir,os.getcwd());os.chdir(self.folder)
        (self.folder/'prototyp.html').write_text(PAGE,encoding='utf-8')

    def run_check(self,*args):
        out=io.StringIO()
        with redirect_stdout(out),redirect_stderr(out):code=check.main(['prototyp.html',*args])
        return code,out.getvalue()

    def test_without_a_browser_it_says_so(self):
        with patch.object(check,'browser',return_value=None):self.assertEqual(self.run_check()[0],3)
        with patch.object(check,'browser',return_value='/gibt/es/nicht'):
            code,text=self.run_check()
        self.assertEqual(code,3);self.assertIn('nicht im Browser geprüft',text)

    @unittest.skipUnless(check.browser(),'kein Browser installiert')
    def test_pictures_and_click_tests(self):
        code,text=self.run_check('--width','400')
        self.assertEqual(code,0,text)
        self.assertTrue((self.folder/'.ui-check/prototyp-start-400.png').is_file())
        self.assertEqual((self.folder/'.ui-check/.gitignore').read_text(),'*\n')
        (self.folder/'t.js').write_text("document.querySelector('button').click();console.log(document.body.textContent.includes('gespeichert')?'ok':'FEHLER')")
        self.assertEqual(self.run_check('--test','t.js'),(0,'Konsole: ok\n'))
        (self.folder/'t.js').write_text('gibtEsNicht()')
        self.assertEqual(self.run_check('--test','t.js')[0],1)


if __name__=='__main__':unittest.main()
