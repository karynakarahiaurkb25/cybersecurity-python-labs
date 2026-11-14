# Лабораторна робота №4: Інтеграція із зовнішніми Web API та автоматизоване тестування

Консольна CLI-утиліта для отримання інформації про вразливості з Національної бази даних вразливостей (NVD CVE API 2.0), валідації структури відповіді, застосування правил аналізу оцінок CVSS v3.1 та формування стандартизованого JSON-звіту.

---

## 1. Індивідуальний варіант та правило аналізу

* **Номер варіанта:** `12`[cite: 12]
* **Метрика CVSS v3.1:** `confidentialityImpact` (вплив на конфіденційність)[cite: 5, 12]
* **Поріг оцінки (`threshold`):** `6.0`[cite: 12]
* **Очікуване значення (`expected`):** `"LOW"`[cite: 12]
* **Логіка відбору (`decision`):**
  * `"not_found"` — запис про вразливість відсутній у відповіді[cite: 9];
  * `"rejected"` — статус вразливості `vulnStatus` дорівнює `"Rejected"`[cite: 9];
  * `"insufficient_data"` — відсутній статус `vulnStatus`, відсутня оцінка CVSS v3.1 або відсутнє поле `confidentialityImpact`[cite: 9];
  * `"review"` — базова оцінка `baseScore >= 6.0` і водночас `confidentialityImpact == "LOW"`[cite: 9, 12];
  * `"other"` — даних достатньо, але поєднання умов порогу та ознаки не виконується[cite: 9].

---

## 2. Встановлення залежностей

Усі команди виконуються з кореневої директорії репозиторію `cybersecurity-python-labs` в активованому віртуальному середовищі (Python 3.12+)[cite: 2]:

```bash
# 1. Активація віртуального середовища
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux / macOS:
source venv/bin/activate

# 2. Встановлення залежностей із файлу requirements.txt
pip install -r requirements.txt
```

## 3. Команди запуску утиліти

```
1. Локальний режим
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json

2. Віддалений режим(запит до NVD API 2.0)
python -m labs.lab04.main --cve CVE-2021-44228
```
## 4. Формат вихідного JSON-звіту

```
{
  "cve_id": "CVE-2099-10001",
  "variant": 12,
  "description": "Synthetic vulnerability for offline API testing.",
  "vuln_status": "Analyzed",
  "cvss_version": "3.1",
  "score": 9.8,
  "score_source": "nvd@nist.gov",
  "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  "rule": {
    "threshold": 6.0,
    "field": "confidentialityImpact",
    "expected": "LOW"
  },
  "observed": "HIGH",
  "decision": "other"
}
```

## 5. Команди перевірки (тести та стиль коду)

```
1.Запуск автоматизованих тестів (pytest)
python -m pytest labs/lab04/tests -q

2.Перевірка якості та форматування коду (Ruff)
ruff check labs/lab04
ruff format --check labs/lab04
```
