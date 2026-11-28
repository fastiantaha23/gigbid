from agent.nodes.writer import _result_line


def test_result_line_keeps_decimals():
    assert _result_line("# x\nResult: Flagged 71% of fraud at 0.5% false-positive rate.\n") == "Flagged 71% of fraud at 0.5% false-positive rate"
    assert _result_line("Result: LCP improved from 4.1 s to 1.6 s.") == "LCP improved from 4.1 s to 1.6 s"
