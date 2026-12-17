"""Read-only geographic reference lookup for Predictions v0.4.4.1.
No external dependencies. Never interprets a context anchor as physical exposure.
"""
import argparse, csv, json, pathlib, unicodedata
from collections import defaultdict
SNAPSHOT = '2026-12-12'

def norm(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().replace('ё','е').replace('’',"'").split())

def rows(root, name):
    with (root / (name+'_v0441.csv')).open(encoding='utf-8-sig',newline='') as file:
        return list(csv.DictReader(file))

class Geography:
    def __init__(self, root=None):
        root=pathlib.Path(root) if root is not None else pathlib.Path(__file__).resolve().parent
        self.entities={r['Geo_ID']:r for r in rows(root,'geo_entities')}
        self.scopes={r['Raw_scope_label']:r for r in rows(root,'scope_geo_map')}
        self.nodes={r['Event_ID']:r for r in rows(root,'node_geo_bindings')}
        self.relations=rows(root,'geo_relations')
        self.aliases=defaultdict(set)
        for r in rows(root,'geo_aliases'):
            self.aliases[r['Alias_normalized']].add(r['Geo_ID'])
        self.by_geo=defaultdict(set)
        for key,row in self.nodes.items():
            for geo in filter(None,row['Geo_IDs'].split('|')):
                self.by_geo[geo].add(key)

    def resolve(self, text):
        """Exact reference ID or normalized alias; never fuzzy-match a news mention."""
        if text in self.entities: return self.entities[text]
        ids=self.aliases.get(norm(text),set())
        if len(ids)!=1:
            raise ValueError(f'UNKNOWN_OR_AMBIGUOUS_ALIAS: {text!r}; candidates={sorted(ids)}')
        return self.entities[next(iter(ids))]

    def scope(self, raw_label):
        """Exact original label (including empty); never use default global location."""
        if raw_label not in self.scopes: raise KeyError('UNKNOWN_RAW_SCOPE_LABEL')
        return self.scopes[raw_label]

    def event(self, event_id):
        return self.nodes[event_id]

    def related(self, name):
        entity=self.resolve(name); key=entity['Geo_ID']
        return [r for r in self.relations if r['From_Geo_ID']==key or r['To_Geo_ID']==key]

    def events(self, name, include_children=False, include_members=False, as_of=None, direct_only=False):
        """Reference-snapshot search; children and group membership are opt-in.
        No exposure, route transitivity or inferred economic impact. Historical snapshots not available.
        """
        if as_of is not None and as_of!=SNAPSHOT:
            raise ValueError('HISTORICAL_SNAPSHOT_NOT_AVAILABLE')
        if include_members and as_of!=SNAPSHOT:
            raise ValueError('MEMBERSHIP_REQUIRES_EXPLICIT_SNAPSHOT_DATE')
        entity=self.resolve(name); seen={entity['Geo_ID']}; frontier=set(seen)
        allowed=set()
        if include_children: allowed.update(('STATISTICAL_PART_OF','REFERENCE_PART_OF','LOCATED_IN_REFERENCE'))
        if include_members: allowed.add('MEMBER_OF_SNAPSHOT')
        while frontier:
            children={r['From_Geo_ID'] for r in self.relations if r['To_Geo_ID'] in frontier and r['Relation_type'] in allowed}-seen
            seen.update(children);frontier=children
        keys=set().union(*(self.by_geo[k] for k in seen)); result=[]
        for key in sorted(keys):
            row=self.nodes[key]
            if not direct_only or row['Binding_status']=='DIRECT_REFERENCE': result.append(row)
        return {'Geo_ID':entity['Geo_ID'],'reference_snapshot':SNAPSHOT,'expanded_Geo_IDs':sorted(seen),'count':len(result),'policy':'REFERENCE_SCOPE_ONLY; NOT_EXPOSURE; HYPOTHESIS_ONLY','events':result}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='operation',required=True)
    for key in ['resolve','scope','event','related','events']:
        a=sub.add_parser(key);a.add_argument('value')
        if key=='events':
            a.add_argument('--children',action='store_true');a.add_argument('--members',action='store_true');a.add_argument('--as-of');a.add_argument('--direct-only',action='store_true');a.add_argument('--limit',type=int,default=10)
    args=p.parse_args();g=Geography()
    if args.operation=='events':
        if args.limit<0: p.error('--limit must be >=0')
        r=g.events(args.value,args.children,args.members,args.as_of,args.direct_only);r['events']=r['events'][:args.limit]
    else:r=getattr(g,args.operation)(args.value)
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
