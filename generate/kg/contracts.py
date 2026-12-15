"""Offline AST checks for the published interfaces. Never import a generated module."""
import ast
from pathlib import Path, PurePosixPath

from config import BENCHMARKS


# Value = supported positional arity (min, max), class marker or attribute marker.
# Class checks verify declaration. Function checks cover positional shape only.
CONTRACTS = {
    '44': {
        'data_loader': {'DATA_FILE_PATH':'path', 'load_subway_data':(1,1)},
        'models': {'Edge':'class','Edge.weight':'attr','Edge.line':'attr','Graph':'class',
                   'Graph.set_station_lines':(2,2),'Graph.add_edge':(1,1),'Graph.station_lines':'attr'},
        'pathfinding': {'PathfindingConfig':'class','PathfindingConfig.mode':'attr',
                        'PathfindingConfig.max_transfers':'attr','PathfindingConfig.preferred_lines':'attr',
                        'ShortestPath':'class','ShortestPath.dist_to':'attr',
                        'ShortestPath.path_with_edges':(1,1),'ShortestPath.get_transfer_count':(1,1)},
        'fare_calculator': {'Sum_money':(1,1),'calculate_estimated_time':(2,2)}},
    '37': {
        'lottery_system.models': {'User':'class','Prize':'class'},
        'lottery_system.services.list_manager': {
            'ListManager':'class','ListManager.load_default_list':(0,0),'ListManager.load_custom_list':(1,1),
            'ListManager._load_from_path':(1,1),'ListManager.validate_users':(1,1),'ListManager.get_group_info':(1,1)},
        'lottery_system.services.prize_manager': {
            'PrizeManager':'class','PrizeManager.load_default_prizes':(0,0),'PrizeManager.add_prize':(2,4),
            'PrizeManager.get_prizes':(0,0),'PrizeManager.reorder_prizes':(1,1)},
        'lottery_system.services.lottery_manager': {
            'LotteryManager':'class','LotteryManager._get_eligible_pool':(1,1),'LotteryManager.last_two_draw_results':'attr'},
        'lottery_system.services.result_manager': {
            'Winner':'class','Winner.user':'attr','ResultManager':'class','ResultManager.add_winner':(2,2),
            'ResultManager.get_winners_by_prize':(1,1),'ResultManager.export_to_csv':(1,1)}},
    '29': {
        'globalvar': {'_init':(0,0),'set_value':(2,2),'get_value':(1,1)},
        'system': {'init_system':(0,0)},
        'rider': {'Rider':'class','Rider.move':(0,0),'Rider.orders':'attr','Rider.log':'attr'},
        'order_model': {'Order':'class','Order.id':'attr','Order.status':'attr','Order.assign_to':(1,1)},
        'order': {'find_best_rider_for_order':(1,1)}}
}

UNKNOWN=('unknown','indirect_or_dynamic')
MATCH=('matched',None)


def _literal_path(node):
    """Evaluate a small set of common __file__ expressions against a synthetic directory."""
    if isinstance(node,ast.Name) and node.id=='__file__':
        return PurePosixPath('/project/src/data_loader.py')
    if isinstance(node,ast.Constant) and isinstance(node.value,str):
        return PurePosixPath(node.value)
    if isinstance(node,ast.Attribute) and node.attr=='parent':
        path=_literal_path(node.value)
        return path.parent if path is not None else None
    if (isinstance(node,ast.Subscript) and isinstance(node.value,ast.Attribute) and node.value.attr=='parents'
            and isinstance(node.slice,ast.Constant) and type(node.slice.value) is int):
        path=_literal_path(node.value.value)
        if path is not None and 0 <= node.slice.value < len(path.parents):
            return path.parents[node.slice.value]
    if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
        left,right=_literal_path(node.left),_literal_path(node.right)
        return left/right if left is not None and right is not None else None
    if isinstance(node,ast.Call) and not node.keywords:
        if isinstance(node.func,ast.Attribute) and node.func.attr in ('resolve','absolute') and not node.args:
            return _literal_path(node.func.value)
        args=[_literal_path(a) for a in node.args]
        if args and None not in args:
            name=ast.unparse(node.func)
            if name in ('os.path.join','Path','pathlib.Path','str','os.path.abspath','os.path.realpath'):
                return PurePosixPath(*args)
            if name=='os.path.dirname' and len(args)==1:
                return args[0].parent
    return None


def _indirect(scope, name):
    if isinstance(scope,ast.ClassDef) and (scope.bases or scope.decorator_list or scope.keywords):
        return True
    for node in ast.walk(scope):
        if isinstance(node,(ast.Import,ast.ImportFrom)) and any(
                (a.asname or a.name) in (name,'*') for a in node.names):
            return True
        if isinstance(node,ast.Name) and (node.id in ('exec','setattr') or
                node.id==name and isinstance(node.ctx,ast.Store)):
            return True
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in (
                name,'__getattr__','__getattribute__'):
            return True
    return False


def _check(tree, dotted, spec):
    owner,_,name=dotted.rpartition('.')
    scope=tree
    if owner:
        classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==owner]
        if len(classes)!=1:
            return ('unknown','unresolved_class')
        scope=classes[0]
    if spec=='path':
        values=[n.value for n in tree.body if isinstance(n,(ast.Assign,ast.AnnAssign))
                and any(isinstance(t,ast.Name) and t.id==name
                        for t in (n.targets if isinstance(n,ast.Assign) else [n.target]))]
        if not values:
            return UNKNOWN if _indirect(tree,name) else ('failed','missing_attribute')
        path=_literal_path(values[0]) if len(values)==1 else None
        if path is None or '..' in path.parts:
            return UNKNOWN
        return MATCH if path==PurePosixPath('/project/src/subway_data.json') else ('failed','wrong_data_path')
    if spec=='attr':
        if any(isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=='self'
               and n.attr==name and isinstance(n.ctx,ast.Store) for n in ast.walk(scope)):
            return MATCH
        for n in scope.body:
            if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name:
                return MATCH
            if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets):
                return MATCH
            if isinstance(n,ast.FunctionDef) and n.name==name and any(
                    isinstance(d,ast.Name) and d.id=='property' for d in n.decorator_list):
                return MATCH
        return UNKNOWN if _indirect(scope,name) else ('failed','missing_attribute')
    kind='class' if spec=='class' else ('method' if owner else 'function')
    nodes=[n for n in scope.body if isinstance(n,ast.ClassDef if spec=='class' else ast.FunctionDef)
           and n.name==name]
    if not nodes:
        return UNKNOWN if _indirect(scope,name) else ('failed','missing_'+kind)
    if len(nodes)!=1:
        return UNKNOWN
    if spec=='class':
        return MATCH
    node=nodes[0]
    decorators={ast.unparse(d) for d in node.decorator_list}
    if decorators-{'staticmethod','classmethod'}:
        return UNKNOWN
    bound=int(bool(owner) and 'staticmethod' not in decorators)
    args=node.args
    upper=len(args.posonlyargs)+len(args.args)-bound
    if (upper-len(args.defaults)>spec[0] or (not args.vararg and upper<spec[1])
            or None in args.kw_defaults):
        return ('failed','incompatible_arity')
    return MATCH


def inspect_interface(src, task, interface):
    """Presence/shape checks for a known contract, with explicit unknowns."""
    checks=[]
    if task in CONTRACTS and interface==BENCHMARKS[task]['interface']:
        for module,members in CONTRACTS[task].items():
            base=Path(src).joinpath(*module.split('.'))
            file=base.with_suffix('.py')
            if not file.is_file():
                file=base/'__init__.py'
            tree=None
            if not file.is_file():
                status,reason='failed','missing_module'
            else:
                try:
                    tree=ast.parse(file.read_bytes())
                except (SyntaxError,ValueError,RecursionError):
                    status,reason='failed','syntax_error'
                else:
                    depth=module.count('.')+int(file.name=='__init__.py')
                    bad=any(isinstance(n,ast.ImportFrom) and n.level>depth for n in tree.body)
                    status,reason=('failed','invalid_relative_import') if bad else MATCH
            checks.append(dict(name=module,status=status,reason=reason))
            for key,spec in members.items():
                status,reason=_check(tree,key,spec) if tree else ('unknown','unavailable_module')
                checks.append(dict(name=module+'.'+key,status=status,reason=reason))
    counts={k:sum(c['status']==k for c in checks) for k in ('matched','failed','unknown')}
    known=counts['matched']+counts['failed']
    return dict(total=len(checks),known=known,rate=counts['matched']/known if known else None,
                checks=checks,**counts)
