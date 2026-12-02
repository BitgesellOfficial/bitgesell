#!/usr/bin/env python3
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.

import io
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


LINEARIZE = runpy.run_path(str(Path(__file__).with_name('linearize-hashes.py')))


def response(request_id, result):
    return {'id': request_id, 'result': result, 'error': None}


class LinearizeHashesTest(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.settings = dict(host='localhost', port=1, rpcuser='user', rpcpassword='test',
                             min_height=50, max_height=51, rev_hash_bytes='false')

    def run_batches(self, replies):
        with patch.object(LINEARIZE['BGLRPC'], 'execute', side_effect=replies) as execute:
            with redirect_stdout(self.output):
                LINEARIZE['get_block_hashes'](self.settings, max_blocks_per_call=2)
        return execute.call_args_list

    def test_response_order_across_batches(self):
        self.settings.update(max_height=52, rev_hash_bytes='true')
        requests = self.run_batches([[response(1, '1234'), response(0, 'abcd')],
                                     [response(0, '5678')]])
        self.assertEqual(self.output.getvalue().splitlines(), ['cdab', '3412', '7856'])
        for call, heights in zip(requests, [[50, 51], [52]]):
            self.assertEqual([req['params'][0] for req in call.args[0]], heights)

    def test_in_order_keeps_original_hashes(self):
        self.run_batches([[response(0, 'abcd'), response(1, '1234')]])
        self.assertEqual(self.output.getvalue().splitlines(), ['abcd', '1234'])

    def test_invalid_batch_writes_no_hashes(self):
        for batch in ([], [response(0, 'abcd')], [response(0, 'abcd'), response(0, '1234')],
                      [response(0, 'abcd'), response(2, '1234')],
                      [response(0, 'abcd'), response(True, '1234')],
                      [response(0, 'abcd'), {'id': 1}], {'error': 'bad batch'}):
            with self.subTest(batch=batch), self.assertRaises(SystemExit):
                self.run_batches([batch])
            self.assertEqual(self.output.getvalue(), '')

    def test_rpc_error_uses_request_height(self):
        with self.assertRaisesRegex(SystemExit, 'height 51'):
            self.run_batches([[{'id': 1, 'error': 'not available'}, response(0, 'abcd')]])
        self.assertEqual(self.output.getvalue(), '')

    def test_connection_failure_does_not_write_a_hash(self):
        with self.assertRaises(SystemExit):
            self.run_batches([None])
        self.assertEqual(self.output.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
