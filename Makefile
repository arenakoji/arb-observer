.PHONY: setup test sim screen observe

setup:
	pip install -r requirements.txt

test:
	python -m pytest -q

sim:
	python run.py --mode sim --duration 30 --interval 0.5

screen:
	python discover.py

observe:
	python run.py --mode live --transport poll --duration 600 --interval 3
