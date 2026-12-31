"""Compare M1 descriptions with the whole event and place catalogue, during build only."""
from collections import defaultdict
import re
from .inventory import norm

# Shared named context is evidence of applicability as a question only.
# Regular expressions target classes of subjects, never IDs. Only explicit
# comparisons pass. A candidate cannot create a dependency or a physical limit.
RULES = [
    ("passage", r"панамский канал.+(?:транзит|neopanamax)|через панаму|окно для прохода neopanamax",
     r"перегрузка/ограничение транзита: панамский канал$", "applies", "тот же проход, окно не гарантирует рейс"),
    ("basin", r"рейн при низкой воде", r"уровень воды критически снижается: бассейн рейна$",
     "applies", "уровень в том же бассейне, не порог конкретного судна"),
    ("basin", r"миссисипи при низкой воде|баржи на миссисипи", r"уровень воды критически снижается: бассейн миссисипи$",
     "applies", "низкая вода в том же бассейне, тоннаж неизвестен"),
    ("memory", r"hbm3e", r"дефицит/сокращение доступной мощности: hbm$",
     "applies", "HBM3E входит в HBM, квалификация и наличие конкретного стека не следуют"),
    ("peru", r"вывоз меди из южного перу медный концентрат", r"поставка рудного концентрата или сырья: медные рудники перу$",
     "applies", "совпадают концентрат и регион отправки, не дата доставки"),
    ("cloud", r"cloudflare", r"сбой критических сервисов: cloudflare$",
     "applies", "указана та же платформа, конкретный внешний поставщик не установлен"),
    ("transformer", r"трансформатор", r"срок поставки производственного оборудования: трансформаторы$",
     "applies", "общий класс срока, серия, проект и стадия требуют отдельных привязок"),
    ("logic", r"tsmc.+5 нм|5-нм кристаллов tsmc|производство логики", r"дефицит/сокращение доступной мощности: передовые логические чипы$",
     "candidate", "фабрика и заказ не идентифицированы"),
    ("lithography", r"\beuv\b|литограф", r"доступная мощность литографии euv:", "candidate", "оборудование и мощность фабрики различны"),
    ("resist", r"фоторезист", r"время квалификации.+фоторезисты euv$", "candidate", "нет подтверждённой партии"),
    ("materials", r"галлий", r"концентрация мировых мощностей.+: галлий$", "candidate", "чистота и оборудование"),
    ("magnet", r"магнит[ыа]|ndpr|dy и tb", r"концентрация мировых мощностей.+: неодимовые магниты$", "candidate", "стадия и материал"),
    ("packing", r"cowos", r"мощностей передовой упаковки: 2.5d упаковка$", "candidate", "нет адреса линии"),
    ("film", r"\babf\b", r"подложек abf:", "candidate", "место и стадия"),
    ("lng", r"freeport|fliq1", r"перенаправление партий спг.+экспорт спг сша$", "candidate", "контракт не означает перенаправление"),
    ("bypass", r"ормуз|персидского залива", r"доступные запасы и альтернативные маршруты.+ормуз", "candidate", "обход и запас различны"),
    ("suez", r"суэца|суэцкий", r"перегрузка/ограничение транзита: суэцкий канал$", "candidate", "судо-сутки не определены"),
    ("rice", r"белый рис|белого риса", r"экспортный излишек зерна: рис индии$", "candidate", "нет кода и права экспортёра"),
    ("iv", r"инфузионны|baxter|норт-коув", r"доля стерильных.+: стерильные инфузионные растворы$", "candidate", "заказ и выпуск различны"),
    ("api", r"парацетамол|фарм.+субстанци", r"квалифицированного альтернативного поставщика: фармацевтические субстанции$",
     "candidate", "нет адреса производителя"),
    ("cable", r"подводн.+кабел|подводной линии|запас кабеля|тонга — фиджи|межостровного кабеля",
     r"разрушение критических подводных кабелей", "candidate", "не установлены несколько регионов"),
    ("energy", r"цод.+ирланд|вычислительных мощностей.+ирланд", r"резервной вычислительной мощности.+: ирландия$",
     "candidate", "энергетическое подключение не подтверждает резерв"),
    ("permission", r"импорт машинокомплектов|разрешение.+импортную операцию", r"доля валютных операций.+: конвертация местной валюты$",
     "candidate", "разрешение банка не тождественно конвертации"),
    ("credit", r"аккредитив|торгового кредита|greensill", r"общего посредника: торговое финансирование$",
     "candidate", "нет принадлежности к портфелю"),
    ("fuel", r"дизел.+кредитной линии|кредит.+на нефтепродукты", r"объём предварительно согласованного финансирования.+импортёры топлива",
     "candidate", "нет основания включить страну в группу"),
    ("reinsurance", r"перестрахован|hydra", r"ёмкост. перестрахования", "candidate", "иной сценарий и сублимит"),
]


def align(core):
    names = {k: norm(r["Событие / триггер"]) for k, r in core["E"].items()}
    patterns = [(tag, re.compile(a), [k for k, name in names.items() if re.search(b, name)], status, why)
                for tag, a, b, status, why in RULES]
    places = defaultdict(list)
    for k, r in core["place"].items():
        places[norm(r["Name_RU"])].append(k)
    for space in ("object", "B"):
        for key, row in core[space].items():
            source = space + "/" + key
            label = norm(row["label"] if space == "object" else " ".join(
                row[k] for k in ("family", "product", "stage", "scope", "use")))
            hits = []
            for tag, pattern, targets, status, why in patterns:
                match = pattern.search(label)
                if match:
                    if tag == "transformer" and space == "B" and "трансформатор" not in norm(row["product"]):
                        status, why = "candidate", "сталь относится к входу, срок готового изделия не установлен"
                    for uid in targets:
                        hits.append(dict(rule=tag, target="E/" + uid, status=status,
                                         witness=match.group(), limit=why))
            # Exact identity only of the named place in the family field.
            if space == "B":
                ids = places[norm(row["family"])]
                if len(ids) == 1 and core["place"][ids[0]]["Entity_type"] == "MARITIME_PASSAGE":
                    hits.append(dict(rule="named_place", target="place/" + ids[0], status="context",
                                     witness=row["family"], limit="тождество места, ограничение не место"))
            yield source, sorted(hits, key=lambda h: (h["target"], h["rule"]))
