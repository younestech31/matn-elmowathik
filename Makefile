# واجهة مختصرة لأوامر المستودع — كل هدف يستدعي الأدوات الموثّقة نفسها.
# الاستعمال: make help
.PHONY: help verify seal build test delivery serve audits selftest patches src-check clean

SHELL := /bin/bash
WORK ?= $(TMPDIR)/matn-build
export WORK

help: ## عرض الأهداف
	@printf 'الأهداف المتاحة:\n'
	@awk 'BEGIN{FS=":.*## "} /^[a-zA-Z_-]+:.*## /{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@printf '\nأمثلة: make verify · make build · make delivery VERSION=1.1\n'

verify: ## كل الفحوص الإلزامية (13 فحصًا)
	@./tools/verify-repo.sh

seal: ## إعادة ختم بصمات المخرجات (بعد أي تغيير في الجذر)
	@./tools/seal.sh

src-check: ## مطابقة مرآة src/ للحزم
	@python3 tools/src-unpack.py --check

audits: ## تدقيق أمني شامل (أرشيفات · HTML · أسرار · روابط)
	@python3 tools/audit-zips.py --quiet
	@python3 tools/audit-html.py --quiet
	@python3 tools/audit-secrets.py --quiet
	@python3 tools/check-links.py --quiet

selftest: ## اختبار ذاتي لأدوات الحوكمة
	@./tests/tools-selftest.sh

patches: ## التحقق من صلاحية رقع التحصين
	@./tools/apply-patches.sh --check

build: ## بناء النسخة المحمولة (مطابقة بايتية)
	@./tools/build.sh ui

test: ## اختبارات الوحدة (بعد البناء)
	@./tools/build.sh test

delivery: ## حزمة توزيع ويندوز (VERSION=1.0 افتراضيًا)
	@VERSION=$(VERSION) ./tools/make-delivery.sh

serve: ## معاينة محلية على المنفذ 8080
	@./tools/build.sh serve

clean: ## حذف مخرجات العمل المؤقتة
	@rm -rf "$(WORK)" dist .preview
	@printf 'حُذفت: %s · dist/ · .preview/\n' "$(WORK)"
