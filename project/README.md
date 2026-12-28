# Funny → JVM

Финальная часть [проекта](project_spec.md): компиляция `.funny` в JVM `.class` и проверка результатов на Java. Нужны **Python 3.10+** и **JDK 11+** (`java` и `javac` в `PATH`); сторонние пакеты не нужны. Команды запускаются из корня TVDSL.

## Компиляция и запуск

```bash
python3 -B -m project.compiler compile project/examples/final/demo.funny -o project/build
python3 -B -m project.compiler run project/examples/final/demo.funny --function normalize --args '[[5,2,8,-3]]'
python3 -B -m project.compiler run homeworks/hw6/examples/divide.funny --function divide --args '[17,5]'
```

Первая команда выдаёт `project/build/FunnyModule.class` и два класса рантайма (`ImmutableIntArray.class`, `FunnyLauncher.class`). Один исходный файл — один сгенерированный класс `FunnyModule`; используй разные `-o` для разных модулей. `run` сначала компилирует, затем запускает JVM; ожидаемые результаты команд выше — `[-3, 8, 8, -3]` и `[3, 2]`. `--args` — JSON-массив аргументов (целые и одномерные массивы целых). По умолчанию вызывается `main`, аргументы `[]`. `--no-opt` выбирает IR до оптимизаций; без флага используется оптимизированный IR.

Уже скомпилированный класс можно запустить без Python:

```bash
java -cp project/build FunnyLauncher divide 17 5
```

Для этой команды сначала скомпилируй `homeworks/hw6/examples/divide.funny` в `project/build`; `run` из предыдущего блока уже это делает. JVM выдаёт результат в JSON-совместимой форме, а при исключении печатает его тип/стек и завершает процесс с ненулевым кодом:

```bash
python3 -B -m project.compiler run project/examples/final/demo.funny --function trap
python3 -B -m project.compiler run project/examples/final/demo.funny --function update --args '[[10,20],2,5]'
```

Ожидаются соответственно `ArithmeticException` и `ArrayIndexOutOfBoundsException`.

## Тесты

```bash
python3 -B -m unittest discover -s project/tests -v
```

Эталонные результаты и исключения проверяются через `java -Xverify:all` на IR **до и после оптимизации**. Отдельно проверяются диагностики HW3, ABI через `javap` и запуск примера из HW6 через CLI. [Отчёт](REPORT.md) описывает архитектуру, ABI и границы поддержки.

Для показа преподавателю: запусти `normalize`, затем `divide` из HW6, затем `trap` и тесты. Покажи, что `normalize` получает массив, распаковывает пару из `minmax` и возвращает новый массив; `copycheck` проверяет, что обновление не меняет исходный массив и его копию.
