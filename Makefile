.PHONY: test predict list
test:
	python3 -m pytest -q
list:
	python3 tools/predict.py --list
predict:
	python3 tools/predict.py $(N)
