import sys, json, math
sys.path[:0] = ['squared/src','spread/src']
from squared.method import Method
from spread.analysis import Summary
from smanp.plugin import Comparison, Option, calculate, AnalysisContext, run_analysis, Invalid

comparison = Comparison('network','key','view',(Option('a','A'),Option('b','B')))
for name,case in json.load(open('squared/cases.json')).items():
    result = calculate(Method(),case['payload'],comparison)
    assert result.status == 'ready' and result.priorities == case['expected']
    out = run_analysis(Summary(),AnalysisContext(comparison,result))
    assert math.isclose(out['spread'],json.load(open('spread/cases.json'))[name]['expected']['spread'])
    print(name,result,out)
for bad in (0,11):
    try:
        calculate(Method(),{'a':1,'b':bad},comparison)
    except Invalid:
        print('rejected',bad)
    else:
        raise AssertionError(bad)
