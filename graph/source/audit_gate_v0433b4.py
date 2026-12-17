"""Read-only routing and safety gate for v0.4.3.3.b.4. Not a simulator."""
from pathlib import Path
import csv
ROOT=Path(__file__).resolve().parent

def load_routes(path=None):
    with open(path or ROOT/'edge_routes_v0433b4.csv',encoding='utf-8-sig',newline='') as f:
        return {r['Link_ID']:r for r in csv.DictReader(f)}

def route(link_id, *, purpose='REVIEW', routes=None):
    """Returns a review route; never grants permission to propagate or write state."""
    if purpose not in ('REVIEW','SYNTHETIC_DESIGN'):
        raise ValueError('Production / graph write prohibited')
    if routes is None: routes=load_routes()
    r=routes.get(link_id)
    if r is None: raise ValueError('Unknown edge')
    return {**r,'production_allowed':False,'graph_writes':0,
            'permission':'REVIEW_ONLY' if purpose=='REVIEW' or r['Review_route'].startswith(('DEFER','REGISTRY')) else 'ISOLATED_SYNTHETIC_ONLY'}
