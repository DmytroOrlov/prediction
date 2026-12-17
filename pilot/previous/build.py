from predictions_v0446 import *
from html import escape
d=read();f=freeze(d);s=score(f,d)
h="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Predictions · Проверка переноса</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f2f5f4;color:#163431;font:16px/1.5 system-ui}header{background:#123d3a;color:white;padding:20px 6%;font-size:21px;font-weight:700}main{max-width:1070px;margin:auto;padding:3%}section,details{background:white;border:1px solid #d6e0de;border-radius:12px;padding:20px;margin:16px 0}h1{font-size:clamp(25px,4vw,36px);line-height:1.15;letter-spacing:-.7px}h2{font-size:20px;margin:0}p,small{color:#516662}b{color:#146b5d}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:10px 7px;border-bottom:1px solid #e4edea;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#eff4f2}div{overflow:auto}summary{cursor:pointer;font-weight:650}a{color:#126657}i{display:block;height:10px;border-radius:4px;background:#1f7666;margin:4px 0 10px}i.alt{background:#bf7046}.note{background:#fff5e3;padding:15px;border-radius:8px}article{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}article section{margin:0}strong{font-size:22px}</style>
<header>Predictions　·　4.4.6</header><main><h1>Как изменились ошибки на новых данных</h1><p>Панамский канал и добыча нефти в Мексиканском заливе. Ретроспективная проверка с раздельными периодами обучения и оценки.</p>
<p class="note">Во всех трёх сравнениях последний известный уровень оказался точнее в среднем. Оставляем его базой для следующих экспериментов.</p><h2>Средняя абсолютная ошибка</h2><p>Меньше — лучше. Шкала своя у каждого показателя.</p><article>"""
def fmt(x):return f'{x:.2f}'.replace('.',',')
labels=['Все суда','Суда Neopanamax','Остановка добычи нефти']
for name,m in zip(labels,s['mae'].values()):
 h+=f'<section><h2>{name}</h2><small>'+('Процентные пункты' if name==labels[-1] else 'Проходы в сутки')+'</small><p>'
 for k,l in [('base','База'),('adjusted','Модель')]:
  c='alt' if k!='base' else ''
  h+=f'{l}　<strong>{fmt(m[k])}</strong><i class="{c}" style="width:{100*m[k]/max(m.values())}%"></i>'
 h+='</p></section>'
h+='</article>'
notes=['Исходный ориентир по слотам дал ошибку 3,86. Поправка −0,22 снизила её до 3,64. Фактический трафик во все четыре месяца оказался ниже плана.','Для этого класса использована доля 28,57% от общего числа проходов в обучающем периоде. Это часть первого ряда.','Перенесено изменение после Ida за сутки (−1,05 п. п.). После Francine доля выросла, после Helene снизилась. Значения в таблице даны в процентах, ошибки в процентных пунктах.']
for name,rows,note in zip(labels,s['groups'].values(),notes):
 h+=f'<section><h2>{name}</h2><p>{note}</p><div><table><tr><th>Период</th><th>База</th><th>Модель</th><th>Факт</th><th>Ошибка базы</th><th>Ошибка модели</th></tr>'
 for r in rows:
  h+='<tr><td>'+r['key']+'</td>'+''.join('<td>'+fmt(x)+'</td>' for x in [r['forecast']['base'],r['forecast']['adjusted'],r['actual'],r['errors']['base'],r['errors']['adjusted']])+'</tr>'
 h+='</table></div></section>'
h+='<details><summary>Периоды и методика</summary><p>Панама · обучение с декабря 2023 по май 2024. Проверка с июля по октябрь 2024. Для каждого месяца база берёт последний опубликованный отчёт. Доступность принята на следующий день после даты документа. Периоды одного канала связаны между собой.</p><p>Нефть · сопоставлены последовательные бюллетени BSEE. Один обучающий и два проверочных урагана. Объём выборки ограничивает перенос выводов. Время публикации внутри дня не проверено.</p></details>'
for k,l in [('slots','Распоряжения ACP'),('traffic','Отчёты ACP'),('oil','Бюллетени BSEE')]:
 h+='<details><summary>'+l+'</summary>'
 for x in d[k]:
  t={'slots':lambda:f"{x['issue']} · {x['start']} — {x['end']} · {x['count']} слотов/сут.",'traffic':lambda:f"{x['month']} · всего {x['total']}, Neopanamax {x['neo']}",'oil':lambda:f"{x['storm']} · {x['date']} · {fmt(x['percent'])}%"}[k]()
  h+='<p><a href="'+escape(x['url'])+'">'+t+'</a></p>'
 h+='</details>'
(ROOT/'predictions_v0446.html').write_text(h+'</main></html>',encoding='utf-8')
