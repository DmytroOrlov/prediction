"""Offline sandbox calculator. No market data, no causal propagation. Python 3 standard library only."""
import ast, math, operator, json
from pathlib import Path
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.Pow:operator.pow}
def _calc(node, values):
    if isinstance(node,ast.Expression): return _calc(node.body,values)
    if isinstance(node,ast.Name): return values[node.id]
    if isinstance(node,ast.Constant) and type(node.value) in (int,float): return node.value
    if isinstance(node,ast.BinOp) and type(node.op) in OPS:
        a,b=_calc(node.left,values),_calc(node.right,values)
        if isinstance(node.op,ast.Pow) and abs(b)>10: raise ValueError('Exponent outside prototype domain')
        return OPS[type(node.op)](a,b)
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub): return -_calc(node.operand,values)
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('min','max') and not node.keywords:
        return {'min':min,'max':max}[node.func.id](*[_calc(x,values) for x in node.args])
    raise ValueError('Unsupported expression')
def calculate(rule, values, *, sandbox_only=False, scope_confirmed=False):
    if sandbox_only is not True or scope_confirmed is not True: raise ValueError('Sandbox only; manually confirm units, scope, dates and scenario assumptions')
    if rule['kind']=='DEFERRED': raise ValueError('Unresolved definition; no calculator')
    if set(values)!=set(rule['inputs']): raise ValueError('Missing or unexpected parameters')
    for key,unit in rule['inputs'].items():
        val=values[key]
        if type(val) not in (int,float) or not math.isfinite(val): raise ValueError(f'{key}: nonfinite or nonnumeric')
        if unit=='fraction' and not 0<=val<=1: raise ValueError(f'{key}: fraction outside [0,1]')
        if unit.startswith('positive_') and val<=0: raise ValueError(f'{key}: must be positive')
        if unit=='side' and val not in (-1,1): raise ValueError(f'{key}: side must be ±1')
        if unit not in ('rate','side') and not unit.startswith('signed_') and val<0: raise ValueError(f'{key}: negative outside prototype domain')
        if unit in ('count','signed_count') and val!=int(val): raise ValueError(f'{key}: integer required')
    for expr in rule.get('guards',[]):
        if _calc(ast.parse(expr,mode='eval'),values)<0: raise ValueError('Cross-field domain violation: '+expr)
    try: result=_calc(ast.parse(rule['expression'],mode='eval'),values)
    except (ZeroDivisionError,OverflowError) as e: raise ValueError('Invalid arithmetic domain') from e
    if not math.isfinite(result): raise ValueError('Nonfinite output')
    if rule.get('nonnegative_output') and result<0: raise ValueError('Inconsistent negative physical output')
    return result
if __name__=='__main__':
    rules=json.loads(Path(__file__).with_name('rule_catalog_v0433b31.json').read_text(encoding='utf-8'))
    for rule in rules:
        if rule['kind']!='DEFERRED': print(rule['family_id'],calculate(rule,rule['synthetic_inputs'],sandbox_only=True,scope_confirmed=True),rule['output_unit'])
