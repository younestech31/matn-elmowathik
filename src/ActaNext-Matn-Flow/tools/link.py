"""Minimal, count-checked edits against the exact Desk 01 distribution. Do not use on an installed office."""

from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
ADD = ROOT / "module/office"


def require(t, msg):
    if not t:
        raise ValueError(msg)


def copy(lab):
    for f in (ROOT / "module/press/src").glob("flow-*.mjs"):
        require(f.is_file() and not f.is_symlink(), "Bad rendering module")
        shutil.copyfile(f, lab / "press/src" / f.name)
    home = lab / "office"
    for base, pattern in ((ADD, "**/*"), (ROOT / "tests", "flow_*")):
        for f in sorted(base.glob(pattern)):
            if not f.is_file() or "__pycache__" in f.parts:
                continue
            require(
                not f.is_symlink()
                and f.suffix in (".mjs", ".css", ".js", ".vue", ".php", ".py", ".svg", ".sql", ".txt", ".sh"),
                "Unexpected module member: " + f.name,
            )
            name = f.relative_to(ADD) if base == ADD else Path("tests") / f.name
            dest = home / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dest)
            if f.suffix == ".sh":
                dest.chmod(0o700)


def patch(lab):
    office = lab / "office"

    def edit(name, old, new, occ=1):
        path = office / name
        original = path.read_text("utf8")
        require(original.count(old) == occ, f"Wrong Desk revision or duplicate edit in {name}: {old[:70]}")
        path.write_text(original.replace(old, new), "utf8")

    # Leave all document renderer digests, tariffs and journal code unchanged.
    edit(
        "domain/server.mjs",
        "import { handle } from './authority.mjs';",
        """import { handle as desk } from './authority.mjs';
import {service as flowRender} from '../../press/src/flow-service.mjs';
import { digest } from './digest.cjs';
import { rules as follow } from './flow.mjs';
const handle = request => request.op==='flow' ? follow(request.flow,digest) : request.op==='flowRender' ? flowRender(request.render,digest) : desk(request);""",
    )
    edit(
        "routes/api.php",
        "$routes = [",
        """$routes = [
    ['GET', 'flow', 'axBoard'],
    ['POST', 'flow/period', 'axPeriod'],
    ['GET', 'acts/{act}/flow', 'axTracking'],
    ['GET', 'acts/{act}/flow/prints/{num}/{kind}/{extension}', 'axCopy'],
    ['POST', 'acts/{act}/register', 'axRegister'],
    ['POST', 'acts/{act}/publication', 'axPublish'],
    ['POST', 'acts/{act}/fiscal/situation-h', 'axWork'],
    ['GET', 'acts/{act}/fiscal/situation-h', 'axPaper'],""",
    )
    edit(
        "app/Http/OfficeGateway.php",
        "'moneyWords', 'moneyRegister'",
        "'moneyWords', 'moneyRegister', 'axPeriod'",
    )
    edit(
        "app/Http/OfficeGateway.php",
        "            if ($op === 'document') {",
        """            if (in_array($op, ['axTracking','axPaper'],true)) {
                $headers['ETag']=$value['etag'];
            }
            if ($op === 'document') {""",
    )
    edit(
        "app/Services/Db.php",
        "                            'STUDIO_STALE',",
        """                            'FLOW_TAG' => 428,
                            'FLOW_STALE' => 412,
                            'FLOW_STATE', 'FLOW_PROOF', 'FLOW_REF',
                            'STUDIO_STALE',""",
    )
    f = "app/Services/Office.php"
    edit(f, "use Documents, Outputs, Studio;", "use Documents, Outputs, Studio, Tracking;")
    edit(
        f,
        "                'moneyQuote',\n",
        "                'axRegister', 'axPublish', 'axWork',\n                'moneyQuote',\n",
    )
    edit(
        f,
        "            'moneyQuote', 'moneyPost', 'moneyPay' =>",
        """            'axBoard', 'axPeriod', 'axTracking', 'axPaper', 'axCopy' => ['writer','reviewer'],
            'axRegister', 'axPublish', 'axWork' => in_array($data['action'] ?? '', ['verify','correct','withdraw'],true) ? ['reviewer'] : ['writer'],
            'moneyQuote', 'moneyPost', 'moneyPay' =>""",
    )
    edit(
        f,
        "if (in_array($op, ['replace', 'bind'])) {",
        "if (in_array($op, ['replace', 'bind', 'axRegister', 'axPublish', 'axWork'])) {",
    )
    edit(
        f,
        "            'render' => $this->render($d, $data),",
        """            'axRegister','axPublish','axWork' => $this->trackingWrite($op,$d,$data,$tag),
            'render' => $this->render($d, $data),""",
    )
    edit(
        f,
        "            case 'moneyRegister':",
        """            case 'axCopy':
                $file=$this->trackingRead('axTracking',$d);
                return Db::rules('flowRender',['render'=>['file'=>$file]+$args]);
            case 'axBoard':
            case 'axTracking':
            case 'axPeriod':
            case 'axPaper':
                return $this->trackingRead($op,$d,$data);
            case 'moneyRegister':""",
    )
    edit(
        f,
        "            Money::guardArchive($this->db, $a);",
        "            Money::guardArchive($this->db, $a);\n            $this->guardTrackingArchive($d,$a);",
    )
    # Mirror the service only inside portable mode. No browser actor parameters on the network path.
    f = "web/portable/adapter.js"
    edit(f, "ActaNext.Matn.Desk.1", "ActaNext.Matn.Flow.1")
    edit(f, "ax.desk.v1.character", "ax.flow.v1.character", 2)
    edit(f, "const { history, money, ...view } = f;", "const { history, money, filings, ...view } = f;")
    edit(f, "    money: [],", "    money: [],\n    filings: [],")
    edit(
        f,
        "function route(state, path, body, options) {",
        (ROOT / "module/adapter.inc.js").read_text("utf8") + "\nfunction route(state, path, body, options) {",
    )
    edit(
        f,
        "  if (group === 'finance') {",
        """  if (group === 'flow') return flowBoard(o, user, allowed, id, body);
  if (group === 'finance') {""",
    )
    edit(
        f,
        "      f.archived = !!body.archived;",
        """      if (body.archived && f.filings.length) {
        const card = flowCall(o,user,{mode:'card',item:flowItem(o,user,f)});
        require(card.stage === 'done', 'أكمل دورة المتابعة وراجع ورقة العمل قبل الأرشفة.',409);
      }
      f.archived = !!body.archived;""",
    )
    edit(
        f,
        "  if (['finance', 'fees', 'payments'].includes(action))",
        """  if (['flow','register','publication','fiscal'].includes(action)) return flowOne(o,user,f,action,last,body,options);
  if (['finance', 'fees', 'payments'].includes(action))""",
    )
    # Explicit new navigation with a scoped target. A switched user can keep only an assigned target.
    f = "web/common.js"
    edit(f, "  finance: 'المصاريف والتحصيل',", "  finance: 'المصاريف والتحصيل',\n  flow: 'التسجيل والنشر',")
    edit(f, "  ['finance', 'Wallet'],", "  ['finance', 'Wallet'],\n  ['flow', 'Landmark'],")
    edit(
        f,
        "export const events = {",
        "export const events = {\n  FilingRecorded: ['تحديث سجل المتابعة', 'BookMarked', 'blue'],",
    )
    f = "web/App.vue"
    edit(
        f,
        "import Finance from './components/Finance.vue';",
        "import Finance from './components/Finance.vue';\nimport Flow from './flow/Flow.vue';",
    )
    edit(f, "k !== 'finance' || !s.reader", "!['finance','flow'].includes(k) || !s.reader")
    edit(
        f,
        "        <template v-else-if=\"s.page === 'finance' && !s.reader\">",
        """        <template v-else-if="s.page === 'flow' && !s.reader">
          <Flow v-if="!s.reauth && !s.switching && !s.loading" :key="s.user.login + ':' + s.scope" />
        </template>
        <template v-else-if="s.page === 'finance' && !s.reader">""",
    )
    f = "web/store.js"
    edit(f, "    scope: 0,", "    scope: 0,\n    trackingTarget:'',\n    trackingDraft:false,")
    edit(
        f,
        "      if (this.page === 'file' && this.file) return 'file/'",
        "      if(this.page==='flow')return this.trackingTarget?'flow/'+this.trackingTarget:'flow';\n      if (this.page === 'file' && this.file) return 'file/'",
    )
    edit(f, "        initial && !page ? 'finance'", "        initial && !page ? 'flow'")
    edit(
        f,
        "        inStudio = this.page === 'models',",
        "        inStudio = this.page === 'models',\n        inFlow=this.page==='flow', oldTracking=this.trackingTarget,",
    )
    edit(
        f,
        "        if (keepStudio) await",
        """        if(inFlow && !this.reader)await this.go('flow', old?.office===this.user.office && this.files.some(f=>f.id===oldTracking)?oldTracking:'','',true,true);
        else if (keepStudio) await""",
    )
    edit(
        f,
        "      if (this.reader && page === 'finance')",
        "      if (this.reader && ['finance','flow'].includes(page))",
    )
    edit(f, "['models', 'finance'].includes(page)", "['models', 'finance','flow'].includes(page)")
    edit(
        f,
        "        this.page = page;",
        "        this.trackingTarget=page==='flow'&&this.files.some(f=>f.id===id)?id:'';\n        this.page = page;",
    )
    edit(
        f,
        "      this.page = 'home';\n      this.loginError",
        "      this.page = 'home';\n      this.trackingTarget='';this.trackingDraft=false;\n      this.loginError",
    )
    edit(
        f,
        "    async safeToLeave() {",
        """    async safeToLeave() {
      if(this.page==='flow'&&this.trackingDraft){
        const discard=await this.ask({title:'لم يُحفظ إجراء المتابعة',body:'هل تريد ترك حقول الإجراء دون تسجيل؟ لن يتغير أي قيد محفوظ.',ok:'ترك الحقول',danger:true});
        if(!discard)return false;
      }""",
    )
    edit(
        f,
        "      if (this.page === 'intake' || this.busy || this.loading) return;",
        "      if (this.page === 'intake' || this.busy || this.loading) return;\n      if(this.page==='flow'&&this.trackingDraft&&!(await this.safeToLeave()))return;",
    )
    f = "web/components/FinanceBook.vue"
    edit(
        f,
        '        <button\n          class="btn desk-finance"',
        '''        <button class="btn go-flow" :disabled="loading || s.busy>0" @click="s.go('flow',s.file.id)"><I name="Landmark" :size="16"/>المتابعة</button>
        <button
          class="btn desk-finance"''',
    )
    edit(
        "tools/portable.mjs",
        "ActaNext · المكتب المتكامل · تجربة محلية",
        "ActaNext · التسجيل والنشر · تجربة محلية",
    )
    # Retain demo and DB setup, provide a distinct disposable test entry point for this new edition.
    p = office / "tools/lab.py"
    v = p.read_text("utf8")
    a = v.index("def acceptance():")
    b = v.index("def session(data):")
    v = v[:a] + (ROOT / "module/test_lab.inc.py").read_text("utf8") + "\n\n" + v[b:]
    a = v.index('                if args.mode == "handoff":')
    b = v.index('                cfg = setup("actanext"', a)
    v = (
        v[:a]
        + """                if args.mode == "follow":
                    exercise_tracking()
                    return
"""
        + v[b:]
    )
    a = v.index('    elif args.mode == "acceptance":')
    b = v.index("    else:\n        data = ROOT", a)
    v = v[:a] + v[b:]
    v = (
        v.replace('"demo", "check", "acceptance", "handoff"', '"demo", "check", "follow"')
        .replace(
            "demo, check, acceptance, handoff (both suites isolated, disposable).",
            "demo, check, follow (disposable acceptance).",
        )
        .replace("handoff", "follow")
        .replace('["server", "edge"]', '["api", "server", "edge", "bridge"]')
        .replace("default=8080", "default=8093")
        .replace("from the Desk release", "from the Flow release")
    )
    p.write_text(v, "utf8")

    # Same local HarfBuzz plugin and immutable embedded data as the verified printing kit.
    src = (lab / "press/tools/build.mjs").read_text("utf8")
    code = src[src.index("const hb = {") : src.index("const bundle = await build(")]
    (office / "tools/hb-plugin.mjs").write_text(
        "import {assert} from '../../press/src/inputs.mjs';\n" + code + "\nexport default hb;\n", "utf8"
    )
    edit(
        "tools/portable.mjs",
        "import vue from '@vitejs/plugin-vue';",
        "import vue from '@vitejs/plugin-vue';\nimport hb from './hb-plugin.mjs';",
    )
    edit("tools/portable.mjs", "plugins: [vue()]", "plugins: [vue(),hb]")
    edit(
        "web/portable/adapter.js",
        "export const getBlob = get;",
        """import {devicePrint} from '../../../press/src/flow-device.mjs';
export const getBlob = async path=>{
  const [group,act,flow,prints,num,kind,format]=path.split('/');
  if(group!=='acts'||flow!=='flow'||prints!=='prints')return get(path);
  const file=await get('acts/'+act+'/flow');
  try{return await devicePrint(file,kind,num,format,digest);}
  catch(e){if(e.public)throw new Notice(e.message,409,e.code);throw new Notice('تعذّر تنضيد PDF في هذا المتصفح. افتح الملف مستقلًا أو استخدم Word والنص.',422,'FLOW_PRINT');}
};""",
    )
    edit(
        "web/App.vue",
        "import Flow from './flow/Flow.vue';",
        "import Flow from './flow/Flow.vue';\nimport FlowAlerts from './flow/FlowAlerts.vue';",
    )
    edit("web/App.vue", "    s.studioDirty ||", "    s.trackingDraft ||\n    s.studioDirty ||")
    edit(
        "web/App.vue",
        '<template v-if="s.reminders.length && !s.reader"',
        '''<FlowAlerts v-if="!s.reader && !s.switching && !s.reauth" :key="s.scope"/>
              <template v-if="s.reminders.length && !s.reader"''',
    )
    edit(
        "web/App.vue",
        "dot: s.reviewList.length || s.reminders.length",
        "dot: s.reviewList.length || s.reminders.length || s.trackingDue",
    )
    edit("web/store.js", "    trackingDraft:false,", "    trackingDraft:false,trackingDue:0,")
    edit("web/store.js", "      this.scope++;", "      this.scope++;this.trackingDue=0;")
    edit(
        "web/store.js",
        "page==='flow'&&this.files.some(f=>f.id===id)?id:'';",
        "page==='flow'&&(id==='period'||this.files.some(f=>f.id===id&&f.act))?id:'';",
    )
    edit(
        "web/store.js",
        "          this.reauth = false;",
        """          this.reauth = false;
          if(inFlow){
            const assigned=!this.reader && (oldTracking==='period'||this.files.some(f=>f.id===oldTracking&&f.act));
            this.trackingTarget=assigned?oldTracking:'';
            this.trackingDraft=false;
            if(this.reader)this.page='home';
            this.updateUrl(true);
            this.notify(!assigned&&oldTracking?'أُغلقت متابعة الملف غير المتاح.':'تجدّدت الجلسة. راجع السجل قبل تكرار أي إجراء.','info');
            return;
          }""",
    )
    edit(
        "web/store.js",
        "'انتهت الجلسة. ' +",
        "'انتهت الجلسة. ' + (this.trackingDraft?'طُويت حقول المتابعة. تحقّق من آخر قيد قبل إعادة الإدخال. ':'') +",
    )
    edit(
        "web/store.js",
        "        if (scope === this.scope) this.notify('حُدِّثت بيانات المكتب');",
        """        if(scope===this.scope && this.page==='flow'){
          if(this.trackingTarget!=='period'&&!this.files.some(f=>f.id===this.trackingTarget&&f.act))this.trackingTarget='';
          this.trackingDraft=false;
          this.invalidateDocumentRequests();this.updateUrl(true);this.notify('حُدِّثت بيانات المكتب');
        }else if (scope === this.scope) this.notify('حُدِّثت بيانات المكتب');""",
    )
    edit("web/common.js", "'ax.session'", "'ax.flow.v1.session'", 3)

    edit("web/icons.js", "} from 'lucide-vue-next';", "} from './flow-icons.js';")
    # Keep the temporary databases and PHP pools modest even for parallel-tab QA.
    edit("tools/lab.py", "shared_buffers=32MB", "shared_buffers=16MB")
    edit("tools/lab.py", 'local["PHP_CLI_SERVER_WORKERS"] = "3"', 'local["PHP_CLI_SERVER_WORKERS"] = "2"')
    f = "web/components/Directory.vue"
    edit(
        f,
        "اختبر دورة البيع من استقبال الملف إلى تنزيل مسودة Word.",
        "اختبر البيع من استقبال الملف إلى المراجعة والتحصيل ثم التسجيل والنشر والأرشفة التدريبية.",
    )
    edit(
        f,
        "    'لا يملك قبول عمله أو تعديل عقد قيد المراجعة.',",
        "    'يفتح المتابعة ويُدخل مراجع التمرين ويحيل ورقة العمل الجبائية.',\n    'لا يملك قبول عمله أو تعديل عقد قيد المراجعة.',",
    )
    edit(
        f,
        "    'تعديل تكليف الكاتب الثاني والقارئ من بيانات الملف.',",
        "    'يفحص الردود وورقة العمل ويعيدها للتصحيح أو يؤكّدها. يوقف الدورة بسبب.',\n    'تعديل تكليف الكاتب الثاني والقارئ من بيانات الملف.',",
    )
    edit(
        f,
        "لا يمكنه تعديل ملف أو إصدار قرار أو فتح المالية.",
        "لا يمكنه تعديل ملف أو إصدار قرار أو فتح المالية أو المتابعة.",
    )
    edit(
        f,
        "const guide = [",
        """const guide = [
  ['Landmark','ابدأ بالملف الجاهز','في «التسجيل والنشر» اضغط «بدء المتابعة». جرّب في وهران العقد المنتهي بـ 0002 عند توفره. اشترطنا اعتمادًا داخليًا واكتمال الوثائق والسداد. المواعيد يحدّدها الفريق للتذكير لا لاحتساب أجل قانوني.'],
  ['Map','دوّن مرجعين مختلفين','اختر الشهر وحده أولًا. يقترح الزر بيانات لكل إيداع وردّ بمرجع يبدأ بـ SIM-. يحفظ الكاتب ويراجع حساب مستقل. كرّر ذلك للشهر ولكل قناة إضافية. لا اتّصال بأي جهة خارجية.'],
  ['FileSpreadsheet','طابق ورقة العمل','يتحقق الكاتب من المراجع والمبالغ ويحيل الورقة للمراجعة. بعد التأكيد تتاح نسخ عربية وفرنسية وملخص حسب يوم التسجيل. أوقف الدورة بسبب عند تغيّر السداد أو العقد؛ لا تُحذف القيود التاريخية.'],
  ['Printer','ميّز ملفات الطباعة','من المتابعة نزّل مراجع المعاملة وورقة العمل مباشرة. مركز الطباعة مخصّص لمسودات العقد الأصلية ودفتر التحصيل، لا لإعادة فتح هذه الحزم أو أي ملف Word خارجي. التحقق من PDF/A إجراء مستقل.'],""",
    )
    edit(
        f,
        "كل البيانات مشتركة بين مستعملي بيئة العرض.",
        "{{s.portable?'هذه التجربة على جهازك وحده.':'تُشارك البيانات بين مستعملي بيئة العرض ضمن نطاق التكليف.'}}",
    )
    # Use the original end-to-end Office / Press Desk exercises against this integrated
    # edition. Enter through its actual inbox, then switch to the Finance view.
    f = "tests/desk_ui.py"
    edit(f, "ActaNext-Desk-AR.html", "ActaNext-Flow-AR.html")
    edit(f, "ActaNext.Matn.Desk.1", "ActaNext.Matn.Flow.1")
    edit(f, "ax.desk.v1.character", "ax.flow.v1.character")
    edit(
        f,
        "        self.find_ui = frame.locator\n        self.board()",
        """        self.find_ui = frame.locator
        self.find_ui(".fl-board").wait_for(timeout=50000)
        self.wait()
        self.c('.navlink[title="المصاريف والتحصيل"]')
        self.board()""",
    )
    edit(
        f,
        '("handoff_" + mode + "_qa")',
        '("ax_bridge_qa" if mode == "server" else "handoff_" + mode + "_qa")',
    )
