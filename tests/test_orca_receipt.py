"""Orca真实回执形状的最小契约测试，不启动客户worker。"""
import copy
import unittest

from tools.control import Denied
from tools.orca_receipt import normalize_dispatch


def payload():
    return dict(ok=True, result=dict(
        dispatch=dict(id='ctx_123456789abc', status='dispatched', processIncarnation='structured:s1'),
        observation=dict(status='live', exactWorker=True),
        worker=dict(dispatchId='ctx_123456789abc', worktreeId='folder::path',
                    effects=[dict(role='agent', sessionId='s1')],
                    startOptions=dict(resolvedWorktreeId='folder::path', mode=dict(mode='structured'),
                                      launch=dict(effective=dict(agent='claude', model='group/xingchi-gpt6[1m]', effort='xhigh'))))))


class TestOrcaReceipt(unittest.TestCase):
    def test_exact_contract(self):
        receipt = normalize_dispatch(payload(), 'ctx_123456789abc', 'folder::path')
        self.assertEqual(receipt['sessionId'], 's1')
        self.assertEqual(receipt['launch']['effort'], 'xhigh')

    def test_mismatch_closed(self):
        for kind in ['mode', 'model', 'session', 'workspace', 'exact', 'ended', 'missing']:
            data = copy.deepcopy(payload())
            r = data['result']
            if kind == 'mode':
                r['worker']['startOptions']['mode']['mode'] = 'terminal'
            elif kind == 'model':
                r['worker']['startOptions']['launch']['effective']['model'] = 'default'
            elif kind == 'session':
                r['worker']['effects'][0]['sessionId'] = 'wrong'
            elif kind == 'workspace':
                r['worker']['worktreeId'] = 'wrong'
            elif kind == 'exact':
                r['observation']['exactWorker'] = False
            elif kind == 'ended':
                r['dispatch']['status'] = 'completed'
            else:
                del r['worker']['startOptions']
            with self.subTest(kind=kind), self.assertRaises(Denied):
                normalize_dispatch(data, 'ctx_123456789abc', 'folder::path')
