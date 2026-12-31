# X-008 · Перенос 4.4.1 и M1 в G

[Исходный отчёт](https://github.com/DmytroOrlov/prediction/blob/research-x008/docs/research/R-009.md) · [Инструкция](https://github.com/DmytroOrlov/prediction/blob/research-x008/docs/simulation/transfer/READBACK.md) · [Исследовательская ветка с материалами ревью](https://github.com/DmytroOrlov/prediction/tree/research/full-transfer)

Тег research-x008 фиксирует коммит f77f1f274e07bddbfd85222f14dd89fa988fd1f7. База патча и Git bundle — 41677f818079ea85bde93cdf0ab1d7d26730dacb. Сохранены 18 коммитов. Автономный комплект X008.zip содержит исходники, результаты, патч, bundle и проверочные журналы. Распакуйте и откройте НАЧАТЬ.md. Python 3.9+, стандартная библиотека.

При скачивании отдельных файлов в одну папку проверьте SHA256SUMS до распаковки. Для проверки полного экспорта в отдельный каталог result положите только manifest.json и 26 перечисленных в нём файлов. Для запроса по ID достаточно G.json.gz и кода. VERIFICATION.json содержит замеры чистых сборок, opening.json — проверку исходного ZIP.

Из корня кода с result рядом с ним можно выполнить

```sh
python -m research.transfer query ../result/G.json.gz E6224 --brief
python -m research.transfer run ../result
python -m research.transfer verify ../result
python -m research.transfer build ../new-build
python -m research.transfer compare ../result ../new-build
```

SHA-256 канонического G после распаковки gzip — `c2402b975b0fce97034772105d44ea5b302d74d64db1e7fd8edf9decb2eabef5`. Контрольные суммы файлов G.json.gz и X008.zip в SHA256SUMS относятся к сжатым байтам.

Все 32 227 версий сохранены. Для 27 953 полностью выражены различия по вопросам опыта, 3 853 частично, 421 только сохранена. Конкретных подтверждённых X нет. Старые L автоматически не активированы. Все подстановки учебные. Архитектура остаётся гипотезой.
