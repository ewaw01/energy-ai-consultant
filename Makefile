# Быстрые команды проекта. Windows-эквиваленты — в README.md.
# Владелец — Соня (каркас), дополняют все по мере роста проекта.

.PHONY: test lint eval submit run-ml

# Тесты каркаса и ядра (без базы знаний и модели)
test:
	python -m pytest tests/ -q

# Проверка синтаксиса всех корневых .py (то, что уйдёт в сабмит)
lint:
	python -m compileall -q *.py ml-service/main.py

# Локальная оценка на демо-вопросах (задача 4.1)
eval:
	python eval.py

# Локальный прогон сабмита: положить questions.csv и knowledge-base.zip
# в ./data (или задать DATA_DIR), результат — ./submission.csv
run-solution:
	python solution.py

# Сборка ZIP для платформы: ТОЛЬКО корневые .py и requirements.txt,
# файлы в корне архива, без папок (регламент §4)
submit:
	rm -f submission.zip && zip submission.zip \
		_stub.py engine.py llm_client.py prompts.py retrieval.py solution.py \
		requirements.txt

# Локальный запуск ml-service (для отладки с бэкендом)
run-ml:
	cd ml-service && uvicorn main:app --reload --port 8000
