# RailsConverter

**ZDSimulator → Open Rails / MSTS** · Windows x64 · Qt 6

RailsConverter переносит главные пути маршрута ZDSimulator, их продольный профиль и положение светофоров в структуру файлов MSTS для Open Rails. Работает локально и оставляет исходный маршрут без изменений.

[Скачать версию для Windows](https://github.com/TechNoLimitDEV/Railsconverter/releases) · [Проверка форматов](https://github.com/TechNoLimitDEV/Railsconverter/actions/workflows/check.yml) · [Сообщить об ошибке](https://github.com/TechNoLimitDEV/Railsconverter/issues)

## Быстрый старт

1. Распакуйте весь архив `RailsConverter-Windows-x64.zip` и запустите `RailsConverter.exe`.
2. Выберите папку маршрута ZDSimulator, в которой находится `route1.trk`. Распакуйте архив маршрута заранее.
3. Проверьте число путей, секций и сигналов. На графике показаны высоты первого пути, засечки отмечают светофоры.
4. Выберите имя новой папки результата вне исходного каталога и нажмите **Конвертировать**. Если папка уже существует, выберите другое имя.
5. Откройте результат и проверьте `report.json`. В нём перечислены предупреждения, пропущенные файлы, привязки сигналов и исходные параметры секций.

Для проверки в Open Rails добавьте папку результата как отдельный каталог содержимого. В корне должны находиться `GLOBAL`, `ROUTES` и `TRAINS`. Для поездки понадобятся собственные совместимые локомотивы и составы. Храните каждый результат отдельно. Не заменяйте файлы GLOBAL в своей установке игры.

## Что переносится в 0.1.0

| Источник | Результат |
| --- | --- |
| Текстовый route1.trk и необязательный route2.trk | Координаты и высоты, секции TrackDB, отдельные пути .pat, локальная система координат от начала первого пути |
| svetofor1.dat, svetofor2.dat и файлы с суффиксом _reverse | Положение и направление сигналов, связи между TrackDB и WORLD, одна упрощённая трёхзначная модель |
| Электрификация в TRK | Признак электрификации маршрута и опоры на соответствующих секциях |
| speeds1.dat и speeds2.dat | Максимум по маршруту, при отсутствии данных 80 км/ч. Интервалы сохраняются в отчёте |
| Кодировки | UTF-8, UTF-16 с BOM и Windows-1251 |

**Границы первой версии.** Это частичный перенос. Два главных пути независимы. Стрелки, боковые пути, станционные зависимости, оригинальные модели, ландшафт, звуки и сценарии не переносятся. Под путями используется техническая поверхность. Перемена рода тока не воспроизводится. Папки только с profile.dat без route1.trk не поддерживаются. Экспорт рассчитан на Open Rails. Загрузка в классическом Microsoft Train Simulator и поездка в симуляторе не проверены.

## Из исходников

Python 3.12 x64. Для графического окна установите зависимости и запустите приложение.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Для пакетной конвертации достаточно NumPy. Второй аргумент задаёт новую папку.

```powershell
python exporter.py "D:\ZDSimulator\routes\Example" "D:\Converted\Example_OR"
python -m unittest -v
```

Сценарий CheckRoute.ps1 проверяет чтение файлов библиотеками Open Rails 1.6.1. Для проверки в Windows PowerShell укажите путь к распакованному Open Rails и папку результата.

```powershell
.\CheckRoute.ps1 -OpenRails "D:\OpenRails" -Content "D:\Converted\Example_OR"
```

## Сведения о форматах

Сверка формата TRK и DAT по [проекту RRS](https://github.com/maisvendoo/RRS/tree/v1.10.0-devel/tools/profconv) и [примеру experimental-polygon](https://github.com/maisvendoo/RRS/tree/v1.10.0-devel/routes/experimental-polygon). Описание выходных данных сверялось с [Open Rails](https://github.com/openrails/openrails/tree/1.6.1/Source/Orts.Formats.Msts). Код записи тайлов адаптирован из [Trainz2MSTS-Converter](https://github.com/TechNoLimitDEV/Trainz2MSTS-Converter) от TechNoLimitDEV. Сторонние маршруты и Open Rails в поставку не входят.
