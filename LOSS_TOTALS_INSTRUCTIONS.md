# Інструкція для агента OpenAI Luna: сумарна статистика втрат

Цей етап виконує агент OpenAI/Codex на моделі **`gpt-6-luna`**. Він оновлює
екран «Сумарно» в Black Swan: War Impact Map. Значення є накопичувальними. Якщо
офіційне джерело виправило історичні підсумки вниз, застосовуй його актуальні
значення з прапорцем `--allow-official-corrections`.

## Межі відповідальності агента

1. Візьми всі 15 показників з одного авторитетного, публічного зведення на
   одну дату. Пріоритет — офіційне зведення Генерального штабу ЗСУ. Не
   комбінуй цифри з різних дат, не оцінюй і не екстраполюй відсутні значення.
2. Зафіксуй точну дату зрізу українською й англійською, назву джерела та його
   пряме URL-посилання. Для поля `--source-url` завжди став сторінку зведення
   `https://index.minfin.com.ua/ua/russian-invading/casualties/` (стабільне
   посилання; `--source-name` лишається «Генеральний штаб ЗСУ»). Не став
   посилання на агрегатори й пересказ (Новинарня тощо) і не став пошукову видачу.
3. Звір усі числа з першоджерелом ще раз перед записом. Якщо хоча б один із
   15 показників відсутній або неоднозначний — зупинись і попроси користувача
   уточнити джерело; не публікуй частковий зріз.
4. Оновлюй дані тільки через `tools/update-loss-totals.py`. Не редагуй вручну
   `data/final/loss_totals.json` чи `app/src/main/assets/loss_totals.json`.

Claude/Anthropic не є виконавцем цього етапу. Збір, перевірку, переклад дат і
підготовку команди виконує лише OpenAI Luna.

## Обов'язкові показники

Перед запуском мають бути цілі невід'ємні значення для всіх ключів:

`personnel`, `tanks`, `armored_vehicles`, `artillery`, `mlrs`, `air_defense`,
`aircraft`, `helicopters`, `uav`, `cruise_missiles`, `ships`, `submarines`,
`vehicles_fuel_tanks`, `special_equipment`, `ground_robots`.

## Запис зрізу

Виклич `tools/update-loss-totals.py`, передавши дату, джерело та всі показники.
Шаблон (замінити значення в кутових дужках, самі дужки не передавати):

```powershell
python .\tools\update-loss-totals.py `
  --as-of-uk '<дата українською>' `
  --as-of-en '<date in English>' `
  --source-name '<назва джерела>' `
  --source-url 'https://index.minfin.com.ua/ua/russian-invading/casualties/' `
  --personnel <число> --tanks <число> --armored-vehicles <число> `
  --artillery <число> --mlrs <число> --air-defense <число> `
  --aircraft <число> --helicopters <число> --uav <число> `
  --cruise-missiles <число> --ships <число> --submarines <число> `
  --vehicles-fuel-tanks <число> --special-equipment <число> `
  --ground-robots <число>
```

Скрипт записує однаковий JSON у `data/final/loss_totals.json` та
`app/src/main/assets/loss_totals.json`. За замовчуванням скрипт блокує зниження
будь-якого показника. Використовуй `--allow-official-corrections` лише після
звірки всіх 15 значень з одним актуальним офіційним джерелом, що містить
виправлений накопичувальний підсумок.
Після успішного запису запусти:

```powershell
python .\tools\validate-localization.py
powershell -ExecutionPolicy Bypass -File .\tools\publish-weekly.ps1 -SkipImport -SkipDeploy
```

`publish-weekly.ps1 -SkipImport -SkipDeploy` перебудовує й перевіряє пакет без
пошуку нового тижневого JSON і без розгортання на Firebase. Для одночасного оновлення подій спершу сформуй і
перевір тижневий вхід за `data/weekly/AGENT_INSTRUCTIONS.md`, онови сумарні
втрати цією інструкцією, а потім запусти
`publish-weekly.ps1 -InputFile <файл> -SkipDeploy`. Розгортання можливе лише
після окремої явної вказівки користувача.
