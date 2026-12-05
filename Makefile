# recipes use `target: ; cmd` one-liners so no tab characters are needed
IMG = voiceguard
ENVF = $(if $(wildcard .env),--env-file .env,)
MNT = -v "$(CURDIR)/reports:/app/reports" -v "$(CURDIR)/data:/app/data"

.PHONY: run test local data
run: ; docker build -t $(IMG) . && docker run --rm $(ENVF) -e GEMINI_API_KEY -e GEMINI_MODEL -e VG_LLM_N $(MNT) $(IMG)
test: ; docker build -t $(IMG) . && docker run --rm $(IMG) python -m pytest -q
local: ; python -m pip install -r requirements.txt && cd src && python -m voiceguard.run
data: ; cd src && python -m voiceguard.gen 200