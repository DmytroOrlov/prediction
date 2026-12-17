"""Targeted smoke tests for the geographic reference prototype."""
from geo_lookup_v0441 import Geography, SNAPSHOT
import csv, pathlib

def run():
 g=Geography(); tests=[]
 def check(name,condition):
  tests.append({'Test':name,'Result':'PASS' if condition else 'FAIL'}); assert condition,name
 def rejects(fn):
  try:fn()
  except (ValueError,KeyError):return True
  return False
 check('ISO country resolution',g.resolve('Германия')['ISO2']=='DE' and g.resolve('DEU')['ISO2']=='DE')
 check('Country/area catalog count',sum(x['Entity_type']=='COUNTRY_OR_AREA' for x in g.entities.values())==249)
 check('Suez canal vs Suez-SUMED',g.resolve('Суэцкий канал')['Geo_ID']!=g.resolve('Суэцкий канал/SUMED')['Geo_ID'])
 check('Norway geographical scope distinct from EU membership',not any(r['From_Geo_ID']=='GEO:ISO:NO' and r['To_Geo_ID']=='GEO:BLOC:EU' for r in g.relations))
 check('ECB actor jurisdiction not geography equivalence',g.scope('ЕЦБ')['Binding_role']=='ACTOR_JURISDICTION' and g.scope('ЕЦБ')['Geo_IDs']=='GEO:BLOC:EA')
 check('Empty scope not global',not g.scope('')['Geo_IDs'])
 check('Commodity Oman not country',not g.scope('Oman')['Geo_IDs'])
 check('Software abbreviation not River Po',not g.scope('корпоративное ПО')['Geo_IDs'])
 check('River Po exact context preserved',g.scope('По')['Geo_IDs']=='GEO:AREA:PO')
 check('Digital network not geographic',not g.scope('Ethereum')['Geo_IDs'])
 check('Country qualified scope not whole country',g.scope('США: крупные банки')['Binding_status']=='CONTEXT_ANCHOR')
 check('Group membership without as-of blocked',rejects(lambda:g.events('ЕС',include_members=True)))
 check('Historical expansion blocked',rejects(lambda:g.events('Еврозона',include_members=True,as_of='2025-01-01')))
 ea=g.events('Еврозона',include_members=True,as_of=SNAPSHOT)
 eu=g.events('ЕС',include_members=True,as_of=SNAPSHOT)
 check('EU snapshot 27 and EA snapshot 21',len(eu['expanded_Geo_IDs'])==28 and len(ea['expanded_Geo_IDs'])==22 and 'GEO:ISO:BG' in ea['expanded_Geo_IDs'])
 check('No membership inferred for non-materialized group',g.events('ASEAN',include_members=True,as_of=SNAPSHOT)['expanded_Geo_IDs']==['GEO:BLOC:ASEAN'])
 check('Explicit only vs subtree',g.events('США',include_children=True)['count']>g.events('США')['count']>g.events('США',direct_only=True)['count'])
 check('Event scope lookup',g.event('E0001')['Geo_IDs']=='GEO:ISO:US')
 check('No corridor expansion into country events',not any(x.startswith('GEO:CORRIDOR:') for x in g.events('Германия',include_children=True)['expanded_Geo_IDs']))
 check('USA-China agreement not a transport route',g.scope('США–Китай')['Scope_type']=='MULTI_GEO_CONTEXT')
 check('Scope match fails closed',rejects(lambda:g.scope('NO_SUCH_SCOPE')) and rejects(lambda:g.resolve('NO_SUCH_GEO')))
 check('No duplicate events in membership expansion',len(set(r['Event_ID'] for r in eu['events']))==eu['count'])
 check('All node bindings non-executable',all(x['Execution_status']=='HYPOTHESIS_ONLY' for x in g.nodes.values()))
 return tests
if __name__=='__main__':
 tests=run();print(f'{len(tests)}/{len(tests)} PASS')
