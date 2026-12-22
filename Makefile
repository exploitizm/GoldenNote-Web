# GoldenNote - Build, check, test and preview the static website.
# Copyright (C) 2026 GoldenNote contributors
# SPDX-License-Identifier: GPL-3.0-or-later

SHELL := /bin/bash
.DEFAULT_GOAL := build
PYTHON ?= python3
PORT ?= 8080

.PHONY: build run test verify clean help

build:
	@printf '%s\n' '==> [website] Building and checking site/ into dist/'
	@$(PYTHON) tools/build.py

run: build
	@$(PYTHON) tools/serve.py --dir dist --port $(PORT)

test:
	@printf '%s\n' '==> [website] Running the tests of the build and the local server'
	@$(PYTHON) -m unittest discover -s tests -p 'test_*.py' -v

# Needs Python's playwright with Chromium (pip install playwright && playwright install chromium).
verify: build
	@$(PYTHON) tools/verify.py

clean:
	@rm -rf -- dist build

help:
	@printf '%s\n' \
	  'make          Build site/ into dist/ and check it' \
	  'make run      Serve dist/ on http://127.0.0.1 (PORT=8080)' \
	  'make test     Run the tests' \
	  'make verify   Check dist/ in headless Chromium, screenshots in build/screenshots' \
	  'make clean    Remove dist/ and build/'
