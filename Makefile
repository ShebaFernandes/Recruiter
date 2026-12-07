.PHONY: production-check production-build production-verify production-drift
production-check:
	python3 production/release.py check
production-build:
	python3 production/release.py build
production-verify:
	python3 production/release.py verify
production-drift:
	python3 production/release.py check-live
