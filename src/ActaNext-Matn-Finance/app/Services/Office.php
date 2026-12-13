<?php
namespace App\Services;
use App\Services\Problem as P;
class Office
{
    use Documents, Outputs, Studio;
    public string $o, $m, $role;
    private ?string $command = null;
    public function __construct(public Db $db, public array $actor, public ?string $seedTime = null)
    {
        $this->o = $actor['office'];
        $this->m = $actor['id'];
        $this->role = $actor['duty'];
    }
    public function access(string $did, bool $write): array
    {
        $d = P::found(
            $this->db->one(
                'SELECT d.* FROM dossiers d WHERE d.dossier_id=?' . ($write ? ' FOR UPDATE OF d' : ''),
                [$did],
            ),
        );
        P::found(
            $this->db->val('SELECT true FROM assignments WHERE dossier_id=? AND member_id=?', [
                $did,
                $this->m,
            ]),
        );
        $d['form'] = Db::arr($d['form']);
        return $d;
    }
    public function invoke(
        string $op,
        array $args,
        array $data = [],
        string $tag = '',
        string $key = '',
    ): array {
        $write = in_array(
            $op,
            [
                'create',
                'intake',
                'open',
                'attach',
                'remove',
                'archive',
                'assign',
                'replace',
                'bind',
                'review',
                'comment',
                'restore',
                'studioNew',
                'studioChange',
                'insertLibrary',
                'checkMandate',
                'moneyQuote',
                'moneyPost',
                'moneyPay',
                'moneyChange',
                'render',
            ],
            true,
        );
        $need = match ($op) {
            'create',
            'intake',
            'attach',
            'remove',
            'archive',
            'open',
            'replace',
            'bind',
            'restore',
            'insertLibrary',
            'studioNew'
                => ['writer'],
            'moneyQuote', 'moneyPost', 'moneyPay' => ['writer'],
            'moneyChange' => ($data['action'] ?? '') === 'reverse' ? ['reviewer'] : ['writer'],
            'moneyBook', 'moneyExport', 'moneyPrint', 'moneyWords', 'moneyList', 'moneyRegister' => [
                'writer',
                'reviewer',
            ],
            'assign', 'checkMandate' => ['reviewer'],
            'studioChange' => in_array($data['action'] ?? '', ['publish', 'return'], true)
                ? ['reviewer']
                : ['writer'],
            'comment', 'review', 'render' => ['reviewer', 'writer'],
            default => ['writer', 'reviewer', 'reader'],
        };
        P::require(in_array($this->role, $need, true), 'ليس لحسابك صلاحية تنفيذ هذا الأمر.', 'DENIED', 403);
        $did = $args['dossier'] ?? null;
        $actId = $args['act'] ?? null;
        if (isset($args['job'])) {
            $actId = P::found(
                $this->db->val('SELECT act_id FROM render_jobs WHERE job_id=?', [$args['job']]),
            );
        }
        if (isset($args['artifact'])) {
            $actId = P::found(
                $this->db->val(
                    'SELECT j.act_id FROM render_jobs j JOIN artifacts a USING(office_id,job_id) WHERE a.artifact_id=?',
                    [$args['artifact']],
                ),
            );
        }
        if ($actId !== null) {
            $did = P::found($this->db->val('SELECT dossier_id FROM acts WHERE act_id=?', [$actId]));
        }
        $d = $did !== null ? $this->access($did, $write) : null;
        if (!$write) {
            return $this->read($op, $args, $d, $data);
        }
        P::require(
            (bool) preg_match('/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/D', $key),
            'يلزم مفتاح طلب صالح.',
            'BAD_KEY',
            400,
        );
        if (in_array($op, ['replace', 'bind'])) {
            P::require($tag !== '', 'اقرأ المراجعة قبل الحفظ.', 'PRECONDITION', 428);
            P::require(
                (bool) preg_match('/^"[A-Za-z0-9.:_-]+"$/D', $tag),
                'يلزم وسم مراجعة واحد.',
                'BAD_ETAG',
                400,
            );
        }
        // AXJ/1 for the canonical, parsed command; no session token in the fingerprint.
        $intent = hash(
            'sha256',
            json_encode(
                self::ordered(['operation' => $op, 'path' => $args, 'condition' => $tag, 'body' => $data]),
                JSON_UNESCAPED_UNICODE |
                    JSON_UNESCAPED_SLASHES |
                    JSON_UNESCAPED_LINE_TERMINATORS |
                    JSON_THROW_ON_ERROR,
            ),
        );
        $this->db->val('SELECT pg_advisory_xact_lock(hashtextextended(?,17))', [
            $this->o . '|' . $this->m . '|' . $key,
        ]);
        $this->command = 'cmd_' . substr(hash('sha256', Db::js([$this->o, $this->m, $key])), 0, 36);
        $old = $this->db->one(
            'SELECT intent_sha,safe_response FROM receipts WHERE actor_id=? AND request_key=?',
            [$this->m, $key],
        );
        if ($old) {
            P::require(
                hash_equals($old['intent_sha'], $intent),
                'تغيّر القصد لمفتاح طلب مستخدم.',
                'KEY_REUSE',
                409,
            );
            $prior = Db::arr($old['safe_response']);
            if ($op === 'create') {
                $this->access($prior['id'], false);
            }
            return $prior;
        }
        if ($d && $d['archived'] && !in_array($op, ['archive', 'assign', 'render'])) {
            throw new P(409, 'ARCHIVED', 'أعد الملف من الأرشيف أولًا.');
        }
        $res = match ($op) {
            'create' => $this->create($data),
            'studioNew', 'studioChange' => $this->studioWrite($args['item'] ?? null, $data),
            'checkMandate' => $this->checkMandate($d, $data),
            'intake' => $this->updateIntake($d, $data),
            'archive' => $this->archive($d, $data),
            'attach', 'remove' => $this->evidence($d, $data, $op === 'remove'),
            'assign' => $this->assign($d, $data),
            'open' => $this->open($d, $data),
            'replace', 'bind', 'restore', 'insertLibrary' => $this->save($d, $data, $tag, $op),
            'comment' => $this->comment($d, $data),
            'review' => $this->review($d, $data),
            'render' => $this->render($d, $data),
            'moneyQuote', 'moneyPost', 'moneyPay', 'moneyChange' => $this->money($op, $args, $data, $d),
        };
        $code = self::status($op);
        $this->db->q(
            'INSERT INTO receipts(office_id,actor_id,request_key,intent_sha,status_code,safe_response,command_id) VALUES(?,?,?,?,?,?,?)',
            [$this->o, $this->m, $key, $intent, $code, Db::js($res), $this->command],
        );
        return $res;
    }
    public function commandId(): ?string
    {
        return $this->command;
    }
    public static function status(string $op): int
    {
        return match ($op) {
            'create', 'open', 'attach', 'comment', 'studioNew', 'checkMandate' => 201,
            'render' => 202,
            default => 200,
        };
    }
    private static function ordered(mixed $value): mixed
    {
        if (is_string($value)) {
            return \Normalizer::normalize(str_replace(["\r\n", "\r"], "\n", $value));
        }
        if (is_array($value)) {
            if (!array_is_list($value)) {
                ksort($value);
            }
            foreach ($value as $k => $v) {
                $value[$k] = self::ordered($v);
            }
        }
        return $value;
    }
    public function event(string $did, string $kind, array $detail = []): string
    {
        if ($this->command) {
            $detail['command'] = $this->command;
        }
        $id = Db::id('e');
        $prev =
            $this->db->val(
                'SELECT change_sha FROM audit_events WHERE aggregate_id=? ORDER BY serial_no DESC LIMIT 1',
                [$did],
            ) ?:
            null;
        $at = $this->seedTime ?: gmdate('c');
        $stamp = [
            'eventId' => $id,
            'office' => $this->o,
            'dossier' => $did,
            'actor' => $this->m,
            'action' => $kind,
            'at' => $at,
            'data' => self::ordered($detail),
            'previous' => $prev,
        ];
        $sha = hash('sha256', Db::js($stamp));
        $this->db->q(
            'INSERT INTO audit_events(office_id,event_id,actor_id,aggregate_id,action,change_sha,previous_sha,details,recorded_at) VALUES(?,?,?,?,?,?,?,?,?)',
            [
                $this->o,
                $id,
                $this->m,
                $did,
                $kind,
                $sha,
                $prev,
                Db::js(['at' => $at, 'data' => $detail]),
                $at,
            ],
        );
        $this->db->q('INSERT INTO outbox(office_id,event_id,event_kind,payload_ref) VALUES(?,?,?,?)', [
            $this->o,
            $id,
            $kind,
            $did,
        ]);
        if (!in_array($kind, ['RenderQueued', 'WordCreated', 'RenderFailed'])) {
            $this->db->q('UPDATE dossiers SET updated_at=? WHERE dossier_id=?', [$at, $did]);
        }
        return $id;
    }
    private function money(string $op, array $args, array $data, array $d): array
    {
        $a = $this->act($d['dossier_id']);
        return Money::execute($this, $op, $args, $data, $d, $this->head($a), $a['doc']);
    }
    private function read(string $op, array $args, ?array $d, array $data): array
    {
        switch ($op) {
            case 'moneyRegister':
                return Money::register($this->db, $this->actor, $data);
            case 'moneyList':
                return [
                    'items' => array_values(Money::summaries($this->db, $this->m)),
                    'catalog' => Money::catalog($this->db),
                ];
            case 'moneyExport':
            case 'moneyBook':
            case 'moneyPrint':
                return $this->money($op, $args, $data, $d);
            case 'moneyWords':
                return Money::run(['mode' => 'words', 'body' => $data]);
            case 'studio':
                return $this->studioCatalog();
            case 'workspace':
                $rows = $this->db->all(
                    "SELECT d.dossier_id AS id,d.owner_id AS owner,d.intake_ref AS ref,d.form,d.updated_at AS updated,d.created_at AS created,d.archived, d.generation,a.act_id AS act,coalesce(a.editorial_state,'intake') AS state,a.head_no AS version,(SELECT coalesce(jsonb_agg(b.kind),'[]') FROM active_evidence b WHERE b.dossier_id=d.dossier_id) AS slots,
                     (SELECT count(*) FROM revision_roles r WHERE r.revision_id=a.head_id AND r.act_id=a.act_id AND r.capacity='representative' AND (SELECT c.verdict FROM mandate_checks c WHERE c.act_id=a.act_id AND c.revision_id=a.head_id AND c.generation=d.generation AND c.agent_id=r.role_id ORDER BY c.sequence_no DESC LIMIT 1) IS DISTINCT FROM 'verify') AS pending FROM dossiers d JOIN assignments t USING(office_id,dossier_id) LEFT JOIN acts a USING(office_id,dossier_id) WHERE t.member_id=? ORDER BY d.updated_at DESC,d.intake_ref DESC",
                    [$this->m],
                );
                $studio = $this->studioCatalog();
                $lookup = array_column($studio['releases'], 'recipe', 'releaseId');
                foreach ($rows as &$r) {
                    $r['form'] = Db::arr($r['form']);
                    $recipe = $lookup[$r['form']['chosen'] ?? ''] ?? null;
                    $need = $this->evidenceTypes($r['form']);
                    if (!($recipe['plan'] ?? false)) {
                        $need = array_diff($need, ['plan']);
                    }
                    $r['required'] = count($need);
                    $r['proofs'] = count(array_intersect($need, Db::arr($r['slots'])));
                    unset($r['slots']);
                }
                $team = $this->db->all(
                    'SELECT i.member_id AS id,i.display_name AS name,i.duty FROM ax_auth.identities i JOIN members m USING(office_id,member_id) WHERE i.office_id=? AND m.enabled ORDER BY i.member_id',
                    [$this->o],
                );
                return [
                    'user' => $this->actor,
                    'studio' => $studio,
                    'team' => $team,
                    'files' => $rows,
                    'events' => $this->events(),
                    'reminders' => $this->role === 'reader' ? [] : Money::reminders($this->db, $this->m),
                ];
            case 'file':
                return $this->bundle($d);
            case 'evidenceBody':
                $blob = P::found(
                    $this->db->one(
                        "SELECT e.label,e.media,encode(e.contents,'base64') AS data,e.sha FROM evidence e JOIN active_evidence c USING(office_id,dossier_id,kind,evidence_id) WHERE e.dossier_id=? AND e.evidence_id=?",
                        [$d['dossier_id'], $args['evidence']],
                    ),
                );
                return ['binary' => $blob];
            case 'job':
                return $this->jobStatus($args['job']);
            case 'artifact':
                return $this->artifact($args['artifact']);
            case 'audit':
                return ['items' => $this->events($d['dossier_id'])];
        }
        $a = $this->act($d['dossier_id']);
        if ($op === 'act') {
            return $this->head($a);
        }
        if ($op === 'document') {
            return [
                'cdm' => $a['doc'],
                'etag' => $this->tag($a),
                'rev' => $a['head_id'],
                'sha' => $a['content_sha'],
            ];
        }
        if ($op === 'revisions') {
            return ['items' => $this->versions($a['act_id'])];
        }
        if ($op === 'revision') {
            return ['cdm' => $this->revision($a, $args['revision'])['doc']];
        }
        if ($op === 'validate') {
            $this->pinned($a, $data);
            return $this->validateDoc($a, $d['dossier_id']);
        }
        throw new P(404, 'NOT_FOUND', 'الطلب غير معروف.');
    }
    private function events(?string $did = null): array
    {
        $sql =
            'SELECT a.event_id AS id,a.actor_id AS actor,a.aggregate_id AS dossier,a.action,a.recorded_at AS at,a.details,a.change_sha AS sha,a.previous_sha AS previous FROM audit_events a INNER JOIN assignments f ON f.office_id=a.office_id AND f.dossier_id=a.aggregate_id WHERE f.member_id=?' .
            ($did ? ' AND a.aggregate_id=?' : '') .
            ' ORDER BY a.serial_no DESC' .
            ($did ? '' : ' LIMIT 160');
        $r = $this->db->all($sql, $did ? [$this->m, $did] : [$this->m]);
        foreach ($r as &$v) {
            $details = Db::arr($v['details']);
            $v['details'] = $details['data'];
            $v['at'] = $details['at'];
        }
        return $r;
    }
    private function proofs(string $did): array
    {
        return $this->db->all(
            'SELECT e.kind AS key, e.evidence_id AS id,e.label AS name,e.sample,e.sha,e.issued_by AS actor,e.created_at AS at,octet_length(e.contents) AS size FROM active_evidence a JOIN evidence e USING(office_id,dossier_id,kind,evidence_id) WHERE a.dossier_id=?',
            [$did],
        );
    }
    private function bundle(array $d): array
    {
        $id = $d['dossier_id'];
        $a = $this->act($id, false);
        $assigned = array_column(
            $this->db->all('SELECT member_id FROM assignments WHERE dossier_id=?', [$id]),
            'member_id',
        );
        $res = [
            'id' => $id,
            'ref' => $d['intake_ref'],
            'owner' => $d['owner_id'],
            'form' => $d['form'],
            'created' => $d['created_at'],
            'updated' => $d['updated_at'],
            'generation' => $d['generation'],
            'archived' => $d['archived'],
            'proofs' => $this->proofs($id),
            'assigned' => $assigned,
            'events' => $this->events($id),
            'act' => null,
        ];
        if ($a) {
            $res['act'] = $this->head($a);
            $res['moneyLocked'] = $this->role !== 'reader' && Money::posted($this->db, $a['act_id']);
            $res['checks'] = $this->checks($a['act_id']);
            $res['document'] = $a['doc'];
            $res['versions'] = $this->versions($a['act_id']);
            $res['comments'] = $this->db->all(
                'SELECT c.clause_id AS clause,c.comment_id AS id,c.content AS body,c.actor_id AS actor,c.revision_id AS revision,r.ordinal,c.created_at AS at FROM comments c JOIN revisions r USING(office_id,act_id,revision_id) WHERE c.act_id=? ORDER BY c.created_at DESC',
                [$a['act_id']],
            );
            $res['outputs'] = $this->outputList($a['act_id']);
        }
        return $res;
    }
    private function create(array $body): array
    {
        $f = Db::rules('form', ['form' => $body['form'] ?? []])['form'];
        $this->templateFor($f);
        $id = Db::id('f');
        $yr = (int) new \DateTimeImmutable('now', new \DateTimeZone('Africa/Algiers'))->format('Y');
        $seq = $this->db->val(
            'INSERT INTO counters AS c VALUES(?,?,1) ON CONFLICT(office_id,yr) DO UPDATE SET seq=c.seq+1 RETURNING seq',
            [$this->o, $yr],
        );
        $ref = sprintf('ACT-%d-%04d', $yr, $seq);
        $this->db->q(
            "INSERT INTO dossiers(office_id,dossier_id,type_version_id,owner_id,intake_ref,state,form,created_at) VALUES(?,?,'sale.v1',?,?,'open',?,coalesce(?::timestamptz,now()))",
            [$this->o, $id, $this->m, $ref, Db::js($f), $this->seedTime],
        );
        $this->db->q(
            "INSERT INTO assignments SELECT i.office_id,?,i.member_id FROM ax_auth.identities i JOIN members m USING(office_id,member_id) WHERE m.enabled AND i.office_id=? AND i.duty IN ('writer','reviewer')",
            [$id, $this->o],
        );
        $this->event($id, 'DossierCreated', ['type' => $f['type']]);
        return ['id' => $id, 'ref' => $ref, 'generation' => 1];
    }
    private function guardVersion(array $d, array $data): void
    {
        P::require(
            $d['generation'] === ($data['generation'] ?? null),
            'تغيّرت بيانات الملف في جلسة أخرى. حدّث الملف قبل المتابعة.',
            'STALE_FORM',
            409,
        );
    }
    private function updateIntake(array $d, array $data): array
    {
        $this->guardVersion($d, $data);
        P::require(
            !$this->act($d['dossier_id'], false),
            'عدل القيم المرتبطة من محرّر العقد.',
            'HAS_CONTRACT',
            409,
        );
        $f = Db::rules('form', ['form' => $data['form'] ?? []])['form'];
        $this->templateFor($f);
        $id = $d['dossier_id'];
        $g = $d['generation'];
        if (self::ordered($d['form']) !== self::ordered($f)) {
            $this->clearOldPowers($id, $d['form'], $f);
            $this->db->q('UPDATE dossiers SET form=?,generation=generation+1 WHERE dossier_id=?', [
                Db::js($f),
                $id,
            ]);
            $g++;
            $this->event($id, 'IntakeUpdated');
        }
        return ['id' => $id, 'generation' => $g];
    }
    private function archive(array $d, array $data): array
    {
        $this->guardVersion($d, $data);
        P::require(is_bool($data['archived'] ?? null));
        $id = $d['dossier_id'];
        $a = $this->act($id, false);
        P::require(
            ($a['editorial_state'] ?? '') !== 'review',
            'أعد الملف من المراجعة قبل أرشفته.',
            'REVIEW_PENDING',
            409,
        );
        if ($data['archived']) {
            Money::guardArchive($this->db, $a);
        }
        if ($data['archived'] !== $d['archived']) {
            $this->db->q(
                'UPDATE dossiers SET archived=NOT archived,generation=generation+1 WHERE dossier_id=?',
                [$id],
            );
            $this->event($id, $data['archived'] ? 'Archived' : 'Unarchived');
        }
        return ['id' => $id];
    }
    private function assign(array $d, array $data): array
    {
        $id = $d['dossier_id'];
        $target = $data['member'] ?? '';
        $r = $this->db->one('SELECT duty FROM ax_auth.identities WHERE office_id=? AND member_id=?', [
            $this->o,
            $target,
        ]);
        P::require(
            $r && $r['duty'] !== 'reviewer' && $target !== $d['owner_id'] && is_bool($data['allow'] ?? null),
            'لا يمكن تعديل تكليف هذا العضو.',
        );
        $r = $data['allow']
            ? $this->db->q('INSERT INTO assignments VALUES(?,?,?) ON CONFLICT DO NOTHING', [
                $this->o,
                $id,
                $target,
            ])
            : $this->db->q('DELETE FROM assignments WHERE dossier_id=? AND member_id=?', [$id, $target]);
        if ($r->rowCount()) {
            $this->event($id, $data['allow'] ? 'MemberGranted' : 'MemberRevoked', ['member' => $target]);
        }
        return ['id' => $id];
    }
    private function evidence(array $d, array $data, bool $remove): array
    {
        $id = $d['dossier_id'];
        $this->guardVersion($d, $data);
        $a = $this->act($id, false);
        P::require(
            !$a || $a['editorial_state'] === 'draft',
            'تعديل الوثائق متاح في المسودات فقط.',
            'LOCKED',
            409,
        );
        $kind = $data['key'] ?? null;
        P::require(in_array($kind, $this->evidenceTypes($d['form']), true));
        if ($remove) {
            P::found(
                $this->db
                    ->q('DELETE FROM active_evidence WHERE dossier_id=? AND kind=? AND evidence_id=?', [
                        $id,
                        $kind,
                        $data['id'] ?? '',
                    ])
                    ->rowCount(),
            );
            $this->event($id, 'EvidenceRemoved', ['kind' => $kind]);
        } else {
            $eid = Db::id('proof');
            $sample = ($data['sample'] ?? false) === true;
            if ($sample) {
                $name = 'عينة تدريبية';
                $media = 'text/plain';
                $bytes =
                    "ActaNext · شاهد اصطناعي للاختبار فقط\n" .
                    $d['intake_ref'] .
                    ' / ' .
                    $kind .
                    ' / ' .
                    $eid;
            } else {
                $bytes = base64_decode(is_string($data['content'] ?? null) ? $data['content'] : '', true);
                P::require($bytes && strlen($bytes) <= 2097152, 'اختر وثيقة لا تتجاوز 2 ميغابايت.');
                $media = new \finfo(FILEINFO_MIME_TYPE)->buffer($bytes);
                $ext =
                    ['image/png' => 'png', 'image/jpeg' => 'jpg', 'application/pdf' => 'pdf'][$media] ?? null;
                P::require($ext !== null, 'الأنواع المدعومة: PDF وPNG وJPEG.');
                $name =
                    mb_substr(
                        preg_replace(
                            '/[^\p{L}\p{N} _.-]/u',
                            '',
                            pathinfo(
                                is_string($data['name'] ?? null) ? $data['name'] : 'proof',
                                PATHINFO_FILENAME,
                            ),
                        ),
                        0,
                        70,
                    ) .
                    '.' .
                    $ext;
            }
            $sha = hash('sha256', $bytes);
            $this->db->q(
                "INSERT INTO evidence(office_id,dossier_id,evidence_id,kind,label,media,sha,contents,issued_by,sample,created_at) VALUES(?,?,?,?,?,?,?,decode(?,'base64'),?,?,coalesce(?::timestamptz,now()))",
                [
                    $this->o,
                    $id,
                    $eid,
                    $kind,
                    $name,
                    $media,
                    $sha,
                    base64_encode($bytes),
                    $this->m,
                    $sample ? 'true' : 'false',
                    $this->seedTime,
                ],
            );
            $this->db->q(
                'INSERT INTO active_evidence VALUES(?,?,?,?) ON CONFLICT(office_id,dossier_id,kind) DO UPDATE SET evidence_id=excluded.evidence_id',
                [$this->o, $id, $kind, $eid],
            );
            $this->event($id, 'EvidenceAdded', ['kind' => $kind, 'sha' => $sha, 'sample' => $sample]);
        }
        $this->db->q('UPDATE dossiers SET generation=generation+1 WHERE dossier_id=?', [$id]);
        return ['id' => $id, 'generation' => $d['generation'] + 1];
    }
}
