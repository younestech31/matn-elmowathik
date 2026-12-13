<?php
namespace App\Services;
use App\Services\Problem as P;
/** AXR/1 — separate custodial notes. Never edits evidence, a contract, its approval or any money. */
trait Archive
{
    private function arcRules(array $payload): array
    {
        return Db::rules('archive', ['archive' => $payload]);
    }
    private function arcShape(array $x, array $fields): void
    {
        $k = array_keys($x);
        sort($k);
        sort($fields);
        P::require($fields === $k, 'أرسل حقول الأرشيف المطلوبة فقط.', 'ARC_INPUT');
    }
    // Cover the authorized folders, not the complete office: even counts and snippets are scoped.
    private function arcFolders(array &$alerts): array
    {
        $today = new \DateTimeImmutable('now', new \DateTimeZone('Africa/Algiers'));
        $day = $today->format('Y-m-d');
        $through = $today->modify('+7 days')->format('Y-m-d');
        foreach (Money::reminders($this->db, $this->m) as $r) {
            $alerts[] = [
                'folder' => $r['id'],
                'kind' => 'cheque',
                'due' => $r['due'],
                'late' => $r['due'] < $day,
            ];
        }
        $result = [];
        $recipes = array_column($this->studioCatalog()['releases'], 'recipe', 'releaseId');
        $list = $this->db->all(
            'SELECT d.*,EXISTS(SELECT 1 FROM filings g JOIN acts a USING(office_id,act_id) WHERE a.dossier_id=d.dossier_id) AS tracked FROM dossiers d JOIN assignments f USING(office_id,dossier_id) WHERE f.member_id=? ORDER BY d.intake_ref LIMIT 101',
            [$this->m],
        );
        P::require(count($list) <= 100, 'الحد مئة ملف مكلّف به في هذا المختبر.', 'ARC_LIMIT');
        foreach ($list as $d) {
            $d['form'] = Db::arr($d['form']);
            $id = $d['dossier_id'];
            $keys = $this->evidenceTypes($d['form']);
            if (!($recipes[$d['form']['chosen'] ?? '']['plan'] ?? false)) {
                $keys = array_diff($keys, ['plan']);
            }
            $slots = array_column(
                $this->db->all('SELECT kind FROM active_evidence WHERE dossier_id=?', [$id]),
                'kind',
            );
            $flow = null;
            if ($d['tracked']) {
                $x = $this->trackingRead('axTracking', $d);
                $flow = $this->arcFlow($d, $x);
                if (!$d['archived']) {
                    if ($x['drift'] && $this->role === 'reviewer') {
                        $alerts[] = ['folder' => $id, 'kind' => 'drift', 'due' => '', 'late' => true];
                    }
                    foreach ($x['jobs'] as $k) {
                        $task = $x['current']['slots'][$k];
                        $role = $task['state'] === 'review' ? 'reviewer' : 'writer';
                        if ($this->role === $role && $task['due'] <= $through) {
                            $alerts[] = [
                                'folder' => $id,
                                'kind' => $k,
                                'due' => $task['due'],
                                'late' => $task['due'] < $day,
                            ];
                        }
                    }
                }
            }
            $result[$id] = [
                'required' => array_values($keys),
                'missing' => array_values(array_diff($keys, $slots)),
                'id' => $id,
                'ref' => $d['intake_ref'],
                'address' => $d['form']['address'],
                'archived' => $d['archived'],
                'evidence' => [],
                'flow' => $flow,
            ];
        }
        if (getenv('AX_ALLOW_FILES') === '1') {
            foreach (
                $this->db->all(
                    'SELECT c.dossier_id AS folder,c.evidence_id AS id,e.label AS name,e.sha FROM active_evidence c JOIN evidence e USING(office_id,dossier_id,kind,evidence_id) JOIN assignments f USING(office_id,dossier_id) WHERE f.member_id=? AND NOT e.sample ORDER BY c.kind',
                    [$this->m],
                )
                as $r
            ) {
                $result[$r['folder']]['evidence'][] = $r;
            };
        }
        usort(
            $alerts,
            fn($a, $b) => [$a['due'], $a['folder'], $a['kind']] <=> [$b['due'], $b['folder'], $b['kind']],
        );
        return $result;
    }
    private function arcFlow(array $d, ?array $doc = null): ?array
    {
        $x = $doc ?? $this->trackingRead('axTracking', $d);
        $usable = !$x['drift'] && in_array($x['stage'], ['done', 'worksheet'], true);
        if (!$usable) {
            return null;
        }
        return [
            'last' => $x['last'],
            'seq' => $x['seq'],
            'kinds' => $x['stage'] === 'done' ? ['refs', 'work'] : ['refs'],
        ];
    }
    private function arcOutdated(array $s, ?array $flow): bool
    {
        return in_array($s['type'], ['refs', 'work']) &&
            (!$flow || $s['pin'] !== $flow['last'] || !in_array($s['type'], $flow['kinds'], true));
    }
    private function arcFind(array $data): array
    {
        $q = $this->arcRules(['mode' => 'query', 'q' => $data]);
        $alerts = [];
        $folders = $this->arcFolders($alerts);
        $words = $q['grams'];
        $args = [$this->m];
        $condition = '';
        if (count($words)) {
            $condition = ' AND k.grams @> ARRAY(SELECT jsonb_array_elements_text(?::jsonb))';
            $args[] = Db::js($words);
        }
        $found = $this->db->all(
            'SELECT d.dossier_id,k.card,k.texts FROM scan_docs d JOIN scan_index k USING(office_id,paper_id) JOIN assignments a USING(office_id,dossier_id) WHERE a.member_id=?' .
                $condition .
                ' ORDER BY d.paper_id LIMIT 33',
            $args,
        );
        P::require(count($found) <= 32, 'تجاوز الأرشيف حدّ 32 وثيقة.', 'ARC_LIMIT');
        $rows = [];
        foreach ($found as $r) {
            $card = Db::arr($r['card']);
            $f = $folders[$r['dossier_id']];
            $s = $card['source'];
            if ($s['type'] === 'scan' && getenv('AX_ALLOW_FILES') !== '1') {
                continue;
            }
            if ($s['type'] === 'evidence' && !in_array($s['key'], array_column($f['evidence'], 'id'), true)) {
                continue;
            }
            $stale = $this->arcOutdated($s, $f['flow']);
            $rows[] = ['card' => $card, 'texts' => $stale ? [] : Db::arr($r['texts']), 'stale' => $stale];
        }
        $items = $this->arcRules(['mode' => 'matches', 'rows' => $rows, 'q' => $data]);
        return [
            'items' => $items,
            'folders' => array_values($folders),
            'reminders' => $alerts,
            'scannerConfigured' => ScanGate::configured(),
            'allowFiles' => getenv('AX_ALLOW_FILES') === '1',
            'office' => $this->o,
            'actor' => $this->m,
            'duty' => $this->role,
        ];
    }
    public function arcLoad(string $folder, string $id): array
    {
        $meta = P::found(
            $this->db->val('SELECT meta FROM scan_docs WHERE dossier_id=? AND paper_id=?', [$folder, $id]),
        );
        $log = array_map(
            fn($e) => Db::arr($e['body']),
            $this->db->all('SELECT body FROM scan_log WHERE paper_id=? ORDER BY seq', [$id]),
        );
        return ['meta' => Db::arr($meta), 'events' => $log];
    }
    private function arcBlocked(array $d, array $s): bool
    {
        if ($s['type'] === 'scan') {
            P::found(getenv('AX_ALLOW_FILES') === '1');
        }
        if ($s['type'] === 'evidence') {
            P::found(
                getenv('AX_ALLOW_FILES') === '1' &&
                    $this->db->val('SELECT true FROM active_evidence WHERE dossier_id=? AND evidence_id=?', [
                        $d['dossier_id'],
                        $s['key'],
                    ]),
            );
        }
        return in_array($s['type'], ['work', 'refs'], true) && $this->arcOutdated($s, $this->arcFlow($d));
    }
    private function arcRead(string $op, array $a, array $d): array
    {
        $id = $a['paper'];
        $r = $this->arcLoad($d['dossier_id'], $id);
        $m = $r['meta'];
        $stale = $this->arcBlocked($d, $m['source']);
        $summary = $this->arcRules(['mode' => 'check', 'record' => $r]);
        $this->arcCheckIndex($summary);
        $tag = $summary['card']['tag'];
        if ($op === 'arBytes') {
            P::require(!$stale, 'هذا المصدر يخص قراءة سابقة؛ لا تتاح نسخته للتصدير.', 'ARC_OBSOLETE', 409);
            $raw = $this->db->val("SELECT encode(contents,'base64') FROM scan_docs WHERE paper_id=?", [$id]);
            return [
                'binary' => [
                    'sha' => $m['sha'],
                    'label' => 'AXR-' . $m['ref'] . '-' . substr($m['sha'], 0, 12) . '.' . $m['type'],
                    'media' => ['jpg' => 'image/jpeg', 'png' => 'image/png', 'pdf' => 'application/pdf'][
                        $m['type']
                    ],
                    'data' => $raw,
                ],
            ];
        }
        $pics =
            $summary['preview'] === null
                ? []
                : Db::arr(
                    P::found(
                        $this->db->val('SELECT pictures FROM scan_previews WHERE paper_id=? AND seq=?', [
                            $id,
                            $summary['preview'],
                        ]),
                    ),
                );
        $this->arcPictures($summary, $pics);
        return ['record' => $r, 'photos' => $pics, 'stale' => $stale, 'tag' => $tag];
    }
    private function arcAdd(array $d, array $data): array
    {
        $this->arcShape($data, ['from', 'source', 'title', 'kind', 'settings']);
        [
            'from' => $from,
            'source' => $token,
            'title' => $title,
            'kind' => $kind,
            'settings' => $settings,
        ] = $data;
        $did = $d['dossier_id'];
        $ref = $d['intake_ref'];
        P::require(
            is_string($from) &&
                is_string($token) &&
                is_string($kind) &&
                is_string($title) &&
                is_array($settings),
        );
        $key = $token;
        $pin = null;
        if ($from === 'sample') {
            $path = dirname(__DIR__, 3) . '/archive/samples/ink/';
            $ink = Db::arr(file_get_contents($path . 'index.json'));
            $hit = P::found(
                array_values(
                    array_filter(
                        $ink,
                        fn($x) => $x['key'] === $token &&
                            $x['office'] === $this->o &&
                            str_ends_with($ref, '-' . sprintf('%04d', $x['slot'])),
                    ),
                ),
            );
            $raw = file_get_contents($path . $hit[0]['file']);
            $pin = $hit[0]['sha'];
        } elseif ($from === 'scan' || $from === 'evidence') {
            P::require(
                getenv('AX_ALLOW_FILES') === '1',
                'لا يقبل هذا الخادم إلا عينات المختبر.',
                'FILES_DISABLED',
                403,
            );
            if ($from === 'scan') {
                $raw = base64_decode($token, true);
                $key = 'device';
                P::require($raw !== false && base64_encode($raw) === $token, 'راجع بايتات الصورة.');
            } else {
                $x = P::found(
                    $this->db->one(
                        "SELECT encode(e.contents,'base64') AS data,e.sha FROM active_evidence f JOIN evidence e USING(office_id,dossier_id,kind,evidence_id) WHERE f.dossier_id=? AND f.evidence_id=? AND NOT e.sample",
                        [$did, $token],
                    ),
                );
                $pin = $x['sha'];
                $raw = base64_decode($x['data'], true);
            }
        } elseif (in_array($from, ['work', 'refs'], true)) {
            $file = $this->trackingRead('axTracking', $d);
            $link = $this->arcFlow($d, $file);
            P::require(
                $link && $token === $link['last'] && in_array($from, $link['kinds'], true),
                'تغيّرت المتابعة أو لا توجد نسخة سارية.',
                'ARC_OBSOLETE',
                409,
            );
            $pin = $token;
            $key = (string) $file['seq'];
            $binary = Db::rules('flowRender', [
                'render' => ['file' => $file, 'num' => $key, 'kind' => $from, 'extension' => 'pdf'],
            ])['binary'];
            $raw = base64_decode($binary['data'], true);
            P::require($binary['sha'] === hash('sha256', $raw), 'اختلاف نسخة الطباعة.', 'ARC_INTEGRITY', 409);
        } else {
            throw new P(422, 'ARC_INPUT', 'مصدر غير مدعوم.');
        }
        P::require(
            is_string($raw) && strlen($raw) >= 40 && strlen($raw) <= 4000000,
            'أقصى حجم أربعة ملايين بايت.',
            'ARC_LENGTH',
        );
        if (in_array($from, ['scan', 'evidence'], true)) {
            ScanGate::check($raw);
        }
        $type =
            ['image/png' => 'png', 'image/jpeg' => 'jpg', 'application/pdf' => 'pdf'][
                new \finfo(FILEINFO_MIME_TYPE)->buffer($raw)
            ] ?? null;
        P::require($type !== null, 'الأنواع المقبولة: PDF وPNG وJPEG.', 'ARC_TYPE');
        if ($type === 'pdf') {
            P::require(
                str_starts_with($raw, '%PDF-') && str_ends_with(rtrim($raw, "\r\n\t "), '%%EOF'),
                'راجع بنية ملف PDF.',
                'ARC_TYPE',
            );
        } else {
            $dims = @getimagesizefromstring($raw);
            P::require(
                $dims &&
                    min($dims[0], $dims[1]) >= 80 &&
                    max($dims[0], $dims[1]) <= 6000 &&
                    $dims[0] * $dims[1] <= 12000000,
                'أبعاد الصورة غير مدعومة.',
                'ARC_PIXELS',
            );
        }
        $sha = hash('sha256', $raw);
        if (in_array($from, ['evidence', 'sample'])) {
            P::require($pin === $sha, 'أوقفنا الإدخال لاختلاف البصمة.', 'ARC_INTEGRITY', 409);
        }
        $this->db->val('SELECT pg_advisory_xact_lock(hashtextextended(?,331))', ['arc:' . $this->o]);
        P::require(
            !$this->db->val('SELECT true FROM scan_docs WHERE dossier_id=? AND raw_sha=?', [$did, $sha]),
            'هذه الوثيقة موجودة في الملف. افتح نسختها الأصلية.',
            'ARC_DUPLICATE',
            409,
        );
        $space = $this->db->one(
            'SELECT count(*) AS n,coalesce(sum(octet_length(contents)),0) AS bytes FROM scan_docs',
        );
        P::require(
            $space['n'] < 32 && $space['bytes'] + strlen($raw) <= 24000000,
            'بلغ المكتب حد التمرين: 32 وثيقة أو 24 ميغابايت.',
            'ARC_LIMIT',
        );
        $id = Db::id('paper');
        $meta = [
            'schema' => 'AXR-DOC/1',
            'id' => $id,
            'folder' => $did,
            'ref' => $ref,
            'office' => $this->o,
            'title' => $title,
            'kind' => $kind,
            'type' => $type,
            'bytes' => strlen($raw),
            'sha' => $sha,
            'source' => ['type' => $from, 'key' => $key, 'pin' => $pin],
        ];
        $this->db->q("INSERT INTO scan_docs VALUES(?,?,?,?,?,decode(?,'base64'))", [
            $this->o,
            $did,
            $id,
            $sha,
            Db::js($meta),
            base64_encode($raw),
        ]);
        return $this->arcAppend(['meta' => $meta, 'events' => []], 'add', ['settings' => $settings], '');
    }
    private function arcGuardClosing(string $id): void
    {
        P::require(
            !$this->db->val(
                "SELECT true FROM scan_docs d JOIN scan_jobs j USING(office_id,paper_id) WHERE d.dossier_id=? AND j.phase IN ('waiting','running') LIMIT 1",
                [$id],
            ),
            'أتمم قراءة الوثائق أو ألغ المهام الجارية قبل أرشفة ملف العقد.',
            'ARC_PENDING',
            409,
        );
    }
    private function arcChange(array $d, string $id, array $data, string $tag): array
    {
        $this->arcShape($data, ['op', 'data']);
        $op = $data['op'];
        P::require(
            in_array(
                $op,
                ['hold', 'restore', 'return', 'approve', 'cancel', 'submit', 'retry', 'reopen'],
                true,
            ) && is_array($data['data']),
        );
        $r = $this->arcLoad($d['dossier_id'], $id);
        P::require(
            !$this->arcBlocked($d, $r['meta']['source']),
            'تغيّر مصدر الوثيقة. التاريخ للقراءة فقط.',
            'ARC_OBSOLETE',
            409,
        );
        return $this->arcAppend($r, $op, $data['data'], $tag);
    }
    public function arcPictures(array $x, array $photos): void
    {
        P::require(count($x['images']) === count($photos), 'الصفحات ناقصة.', 'ARC_INTEGRITY', 409);
        $total = 0;
        foreach ($photos as $i => $v) {
            $b = base64_decode($v, true);
            $total += strlen((string) $b);
            P::require(
                $b !== false &&
                    strlen($b) <= 950000 &&
                    $total <= 3200000 &&
                    base64_encode($b) === $v &&
                    hash('sha256', $b) === $x['images'][$i],
                'صورة المعاينة لا تطابق سجلّها.',
                'ARC_INTEGRITY',
                409,
            );
        }
    }
    public function arcCheckIndex(array $x): void
    {
        $r = $this->db->one(
            'SELECT seq,read_seq,card,texts,to_json(grams) AS grams FROM scan_index WHERE paper_id=?',
            [$x['card']['id']],
        );
        P::require(
            $r &&
                $r['seq'] === $x['card']['n'] &&
                $r['read_seq'] === $x['preview'] &&
                self::ordered($x['card']) === self::ordered(Db::arr($r['card'])) &&
                Db::arr($r['texts']) === $x['texts'] &&
                Db::arr($r['grams']) === $x['grams'],
            'يحتاج الفهرس إلى إعادة بناء.',
            'ARC_INDEX',
            409,
        );
    }
    public function arcIndex(array $x): void
    {
        $c = $x['card'];
        $this->db->q(
            'INSERT INTO scan_index VALUES(?,?,?,?,?,?,ARRAY(SELECT jsonb_array_elements_text(?::jsonb))) ON CONFLICT(office_id,paper_id) DO UPDATE SET (seq,read_seq,card,texts,grams)=(excluded.seq,excluded.read_seq,excluded.card,excluded.texts,excluded.grams)',
            [$this->o, $c['id'], $c['n'], $x['preview'], Db::js($c), Db::js($x['texts']), Db::js($x['grams'])],
        );
    }
    private function arcAppend(array $r, string $op, array $data, string $tag, ?array $photos = null): array
    {
        $m = $r['meta'];
        $id = $m['id'];
        $did = $m['folder'];
        $engine = in_array($op, ['read', 'fail'], true);
        $cmd = $engine ? Db::id('job') : $this->command;
        $action = [
            'op' => $op,
            'at' => new \DateTimeImmutable('now', new \DateTimeZone('UTC'))->format('Y-m-d\TH:i:s.v\Z'),
            'by' => $engine ? 'engine' : $this->m,
            'role' => $engine ? 'worker' : $this->role,
            'command' => $cmd,
            'data' => $data,
        ];
        $state = $this->arcRules(['mode' => 'change', 'record' => $r, 'condition' => $tag, 'action' => $action]);
        $e = $state['entry'];
        $seq = $e['seq'];
        $kind = $engine ? ($op === 'read' ? 'OcrCompleted' : 'OcrFailed') : 'ArchiveEntry';
        $ev = $this->event($did, $kind, [
            'paper' => $id,
            'step' => $op,
            'entry' => $e['sha'],
            'source' => $m['sha'],
            'seq' => $seq,
        ]);
        $this->db->q('INSERT INTO scan_log VALUES(?,?,?,?,?,?)', [
            $this->o,
            $id,
            $seq,
            $ev,
            $e['sha'],
            Db::js($e),
        ]);
        if ($op === 'read') {
            $this->arcPictures($state, $photos);
            $this->db->q('INSERT INTO scan_previews VALUES(?,?,?,?)', [$this->o, $id, $seq, Db::js($photos)]);
        }
        if ($op === 'add' || $op === 'retry') {
            $this->db->q(
                "INSERT INTO scan_jobs(office_id,paper_id,seq,member_id,phase)VALUES(?,?,?,?,'waiting')",
                [$this->o, $id, $seq, $this->m],
            );
        } elseif ($engine || $op === 'cancel') {
            $closed = $this->db->q(
                "UPDATE scan_jobs SET phase=? WHERE paper_id=? AND seq=? AND phase IN ('waiting','running')",
                [['read' => 'completed', 'fail' => 'failed', 'cancel' => 'cancelled'][$op], $id, $seq - 1],
            );
            P::require($closed->rowCount() === 1, 'انتهت المهمة من قبل.', 'ARC_JOB', 409);
        }
        $this->arcIndex($state);
        return ['id' => $id, 'n' => $seq, 'state' => $state['card']['state'], 'tag' => $state['card']['tag']];
    }
    public function arcFinish(array $job, ?array $out, string $code = 'ARC_FAILED'): bool
    {
        $d = P::found(
            $this->db->one('SELECT * FROM dossiers WHERE dossier_id=? FOR UPDATE', [$job['dossier_id']]),
        );
        $id = $job['paper_id'];
        $seq = $job['seq'];
        $j = $this->db->one('SELECT * FROM scan_jobs WHERE paper_id=? AND seq=? FOR UPDATE', [$id, $seq]);
        if (
            !$j ||
            $j['phase'] !== 'running' ||
            $j['attempts'] !== $job['attempts'] ||
            (isset($job['started']) && $j['started'] !== $job['started']) ||
            $j['member_id'] !== $this->m
        ) {
            return false;
        }
        $r = $this->arcLoad($d['dossier_id'], $id);
        $d['form'] = Db::arr($d['form']);
        P::require(count($r['events']) === $seq);
        $valid =
            !$d['archived'] &&
            $this->db->val(
                'SELECT true FROM assignments a JOIN members m USING(office_id,member_id) WHERE m.enabled AND a.dossier_id=? AND a.member_id=?',
                [$d['dossier_id'], $this->m],
            );
        if ($valid) {
            try {
                $valid = !$this->arcBlocked($d, $r['meta']['source']);
            } catch (P $e) {
                if ($e->status !== 404) {
                    throw $e;
                }
                $valid = false;
            }
        }
        if (!$valid) {
            $out = null;
            $code = 'ARC_DENIED';
        }
        $tag = '"axr1.' . $r['events'][$seq - 1]['sha'] . '"';
        if ($out === null) {
            $this->arcAppend($r, 'fail', ['code' => $code], $tag);
        } else {
            $this->arcAppend($r, 'read', $out['result'], $tag, $out['photos']);
        }
        return true;
    }
}
