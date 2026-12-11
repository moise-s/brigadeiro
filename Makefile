PY ?= python3
PYTHONS ?= $(PY)

.PHONY: test privacy build check clean

test:
	@for p in $(PYTHONS); do echo "== $$p"; $$p -I -m unittest discover -s tests -t . || exit 1; done

privacy:
	@if [ -f "$$HOME/.config/brigadeiro/private-words.txt" ]; then $(PY) -I bin/brig privacy .; \
	else echo "privacy: no word list at ~/.config/brigadeiro/private-words.txt, skipped"; fi

build:
	rm -rf build/app dist/brig
	mkdir -p build/app dist
	cp -R brig build/app/brig
	rm -rf build/app/brig/__pycache__
	printf 'import sys\nfrom brig.cli import main\nsys.exit(main())\n' > build/app/__main__.py
	$(PY) -m zipapp build/app -p "/usr/bin/env python3" -o dist/brig
	dist/brig --version

check: test privacy build

clean:
	rm -rf build dist
