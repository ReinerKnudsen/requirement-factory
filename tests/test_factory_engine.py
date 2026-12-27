"""Engine choice: the only place where Claude and Codex differ."""
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import factory_engine as e


class EngineTests(unittest.TestCase):
    def test_codex_worker_may_commit_and_reach_only_its_servers(self):
        with tempfile.TemporaryDirectory() as temp:
            main,tree=Path(temp).resolve()/'main',Path(temp).resolve()/'tree'
            def git(*args):subprocess.run(['git','-C',str(main),'-c','user.name=T','-c','user.email=t@example.test',*args],check=True,capture_output=True)
            main.mkdir();git('init','-q');git('commit','-q','--allow-empty','-m','x');git('worktree','add','-q',str(tree))
            args=e.command('codex',tree,hosts=['gitlab.example.test'])
        self.assertEqual(args[:2],['codex','exec'])
        self.assertEqual(args[-4:],['--cd',str(tree),'--json','-'])
        settings=tomllib.loads('\n'.join(args[i+1] for i,a in enumerate(args) if a=='-c'))
        self.assertEqual((settings['approval_policy'],settings['web_search']),('never','disabled'))
        profile=settings['permissions']['factory']
        self.assertEqual(profile['network']['domains'],{'gitlab.example.test':'allow'})
        shared=main/'.git';own=shared/'worktrees/tree'
        self.assertEqual(profile['filesystem'],{str(shared):'write',str(own):'write',str(shared/'hooks'):'read',str(shared/'config'):'read',
                                                str(own/'commondir'):'read',str(own/'gitdir'):'read'})

    def test_hosts_include_the_api(self):
        self.assertEqual(e.hosts_of('https://gitlab.example.test:8443/a/b','https://gitlab.example.test/a/b.git'),['gitlab.example.test'])
        self.assertEqual(e.hosts_of('https://linear.app/a/team/B','https://github.com/a/b'),
                         ['api.github.com','api.linear.app','github.com','linear.app'])

    def test_claude_runs_headless_with_narrow_tools(self):
        args=e.command('claude',Path('/w'),extra_dirs=[Path('/factory')])
        self.assertEqual(args[:2],['claude','-p'])
        self.assertIn('acceptEdits',args)
        self.assertNotIn('bypassPermissions',args)
        self.assertNotIn('--dangerously-skip-permissions',args)
        self.assertEqual(args[-2:],['--add-dir','/factory'])

    def test_chat_only_reads_and_can_continue(self):
        args=e.chat_command('claude','s-1')
        self.assertIn('--restricted',args)
        self.assertEqual(args[-4:],['--tools','Read,Grep,Glob','--resume','s-1'])
        args=e.chat_command('codex','t-1')
        self.assertEqual(args[args.index('--sandbox')+1],'read-only')
        self.assertEqual(args[-3:],['resume','t-1','-'])
        self.assertNotIn('resume',e.chat_command('codex'))

    def test_unknown_engine_is_refused(self):
        with self.assertRaises(ValueError):e.command('gemini',Path('/w'))

    def test_environment_drops_session_markers_and_empty_secrets(self):
        env=e.environment({'PATH':'/bin','CLAUDECODE':'1','CODEX_THREAD_ID':'t',
                           'ANTHROPIC_API_KEY':'','CLAUDE_CODE_OAUTH_TOKEN':'tok'})
        self.assertEqual(env,{'PATH':'/bin','CLAUDE_CODE_OAUTH_TOKEN':'tok'})

    def test_branch_prefix_names_the_engine(self):
        self.assertEqual(e.branch_prefix('codex'),'codex/re-feature-')
        self.assertEqual(e.branch_prefix('claude'),'claude/re-feature-')


if __name__=='__main__':unittest.main()
