<?php
namespace App\Services;
use App\Services\Problem as P;
trait Documents
{
    private function act(string $did, bool $required = true): ?array
    {
        $a = $this->db->one(
            'SELECT a.*,r.cdm,r.author_id,r.content_sha FROM acts a JOIN revisions r ON a.office_id=r.office_id AND a.act_id=r.act_id AND a.head_id=r.revision_id WHERE a.dossier_id=?',
            [$did],
        );
        if ($required) {
            P::found($a);
        }
        if ($a) {
            $a['doc'] = Db::arr($a['cdm']);
            unset($a['cdm']);
        }
        return $a;
    }
    private function head(array $a): array
    {
        return [
            'id' => $a['act_id'],
            'dossierId' => $a['dossier_id'],
            'state' => $a['editorial_state'],
            'stateVersion' => $a['state_version'],
            'reviewNote' => $a['review_note'],
            'ordinal' => $a['head_no'],
            'revisionId' => $a['head_id'],
            'contentSha256' => $a['content_sha'],
            'etag' => $this->tag($a),
            'author' => $a['author_id'],
        ];
    }
    private function tag(array $a): string
    {
        return '"' . $a['head_id'] . '.' . $a['content_sha'] . '"';
    }
    private function pinned(array $a, array $data): void
    {
        P::require(
            ($data['revisionId'] ?? null) === $a['head_id'] &&
                ($data['contentSha256'] ?? null) === $a['content_sha'],
            'لم يعد الإصدار المحدد هو المراجعة الحالية. أعد تحميل الملف.',
            'STALE_PIN',
            409,
        );
    }
    private function versions(string $aid): array
    {
        return $this->db->all(
            'SELECT revision_id AS id,ordinal,summary,author_id AS author,created_at AS at,content_sha AS sha,restored_from AS source FROM revisions WHERE act_id=? ORDER BY ordinal DESC',
            [$aid],
        );
    }
    private function revision(array $a, string $rid): array
    {
        $r = P::found(
            $this->db->one('SELECT * FROM revisions WHERE act_id=? AND revision_id=?', [$a['act_id'], $rid]),
        );
        $r['doc'] = Db::arr($r['cdm']);
        return $r;
    }
    private function validateDoc(array $a, string $id): array
    {
        $g = $this->db->val('SELECT generation FROM dossiers WHERE dossier_id=?', [$id]);
        $checked = array_keys(
            array_filter($this->activeChecks($a, $g), fn($c) => $c['verdict'] === 'verify'),
        );
        $out = Db::rules('read', [
            'doc' => $a['doc'],
            'checked' => $checked,
            'proofs' => array_column($this->proofs($id), 'key'),
        ]);
        P::require($out['sha'] === $a['content_sha'], 'توقّف العمل لعدم تطابق البصمة.', 'DIGEST', 409);
        return $out['validation'] + ['revisionId' => $a['head_id'], 'contentSha256' => $a['content_sha']];
    }
    private function open(array $d, array $body): array
    {
        $did = $d['dossier_id'];
        $this->guardVersion($d, $body);
        P::require(!$this->act($did, false), 'لهذا الملف عقد بالفعل.', 'HAS_CONTRACT', 409);
        $act = Db::id('act');
        $rev = Db::id('r');
        $release = $this->templateFor($d['form']);
        $result = Db::rules('create', [
            'office' => $this->o,
            'release' => $release,
            'ref' => $d['intake_ref'],
            'form' => $d['form'],
            'space' => $act,
        ]);
        P::require(
            $result['doc']['templateVersionId'] === ($body['templateVersionId'] ?? null),
            'اختر نموذجًا يوافق صنف العقار.',
        );
        if (!$release) {
            $catalog = Db::rules('meta');
            $index = array_search(
                $f = $result['doc']['templateVersionId'],
                array_column($catalog['catalog'], 'template'),
                true,
            );
            P::require(
                $index !== false &&
                    $this->db->val('SELECT source_sha FROM template_versions WHERE template_version_id=?', [
                        $f,
                    ]) === $catalog['digests'][$index],
                'نسخة النموذج تغيّرت؛ يلزم تثبيت إصدار جديد.',
                'TEMPLATE_PIN',
                409,
            );
        }
        $this->db->q('INSERT INTO acts(office_id,act_id,dossier_id,head_id,head_no) VALUES(?,?,?,?,1)', [
            $this->o,
            $act,
            $did,
            $rev,
        ]);
        $this->insertRevision($did, $act, $rev, 1, $result, 'إنشاء العقد من النموذج');
        return $this->head($this->act($did)) + ['actId' => $act, 'changed' => true];
    }
    private function insertRevision(
        string $did,
        string $aid,
        string $rid,
        int $ord,
        array $result,
        string $summary,
        ?string $source = null,
    ): void {
        $d = $result['doc'];
        $f = $result['form'];
        $o = $this->o;
        $this->db->q(
            'INSERT INTO revisions(office_id,act_id,revision_id,ordinal,author_id,template_version_id,cdm,content_sha,created_at,summary,restored_from) VALUES(?,?,?,?,?,?,?,?,coalesce(?::timestamptz,now()),?,?)',
            [
                $o,
                $aid,
                $rid,
                $ord,
                $this->m,
                $d['templateVersionId'],
                Db::js($d),
                $result['sha'],
                $this->seedTime,
                $summary,
                $source,
            ],
        );
        $roleVersions = array_column($d['roles'], 'partyVersionId', 'id');
        $fieldValues = array_column($d['fields'], 'value', 'id');
        foreach ($d['roles'] as $i => $role) {
            $p = match ($role['role']) {
                'buyer' => $f['buyer'],
                'seller' => $f['sellers'][$i],
                'agent', 'manager' => ['kind' => 'person', 'name' => $fieldValues[$role['id']]],
            };
            $party = $aid . '.' . $role['id'];
            $v = $role['partyVersionId'];
            $this->db->q(
                'INSERT INTO party_versions(office_id,party_version_id,party_id,version_no,kind,sealed_payload_key,label) VALUES(?,?,?,?,?,?,?) ON CONFLICT(office_id,party_version_id) DO NOTHING',
                [$o, $v, $party, $ord, $p['kind'], 'rev:' . $rid, $p['name']],
            );
            if ($role['capacity'] === 'representative') {
                $this->db->q(
                    'INSERT INTO mandate_versions VALUES(?,?,?,?,?,?,?) ON CONFLICT(office_id,act_id,mandate_version_id) DO NOTHING',
                    [
                        $o,
                        $aid,
                        $role['mandateVersionId'],
                        $role['id'],
                        $role['representsRoleId'],
                        $v,
                        $roleVersions[$role['representsRoleId']],
                    ],
                );
            }
            $this->db->q(
                'INSERT INTO revision_roles(office_id,act_id,revision_id,role_id,role_key,party_version_id,capacity,represents_role_id,mandate_version_id) VALUES(?,?,?,?,?,?,?,?,?)',
                [
                    $o,
                    $aid,
                    $rid,
                    $role['id'],
                    $role['role'],
                    $v,
                    $role['capacity'],
                    $role['representsRoleId'],
                    $role['mandateVersionId'],
                ],
            );
        }
        $asset = $d['assets'][0]['assetVersionId'];
        $this->db->q(
            'INSERT INTO asset_versions(office_id,asset_version_id,asset_id,version_no,kind,sealed_payload_key,record) VALUES(?,?,?,?,?,?,?) ON CONFLICT(office_id,asset_version_id) DO NOTHING',
            [
                $o,
                $asset,
                $aid . '.property',
                $ord,
                $f['type'],
                'rev:' . $rid,
                Db::js(array_intersect_key($f, array_flip(['area', 'address', 'titleNo']))),
            ],
        );
        $this->db->q('INSERT INTO revision_assets VALUES(?,?,?,?)', [$o, $aid, $rid, $asset]);
        $this->db->q('UPDATE dossiers SET form=?,generation=generation+1 WHERE dossier_id=?', [
            Db::js($f),
            $did,
        ]);
        $this->event($did, $source ? 'Restored' : ($ord === 1 ? 'ActCreated' : 'VersionSaved'), [
            'revision' => $ord,
            'sha' => $result['sha'],
            'from' => $source,
        ]);
    }
    private function save(array $d, array $body, string $tag, string $op): array
    {
        $did = $d['dossier_id'];
        $a = $this->act($did);
        $aid = $a['act_id'];
        $source = null;
        if (!in_array($op, ['restore', 'insertLibrary'], true)) {
            P::require(
                hash_equals($this->tag($a), $tag),
                'حُفظت نسخة أحدث قبل تعديلاتك. احتفظنا بنصك للمقارنة.',
                'ETAG_STALE',
                412,
            );
        } else {
            $this->pinned($a, $body);
        }
        P::require(
            $a['editorial_state'] === 'draft',
            'العقد مقفل أثناء المراجعة أو بعد الاعتماد.',
            'WRONG_STATE',
            409,
        );
        $req = ['base' => $a['doc'], 'space' => $aid, 'form' => $d['form']];
        $summary = 'تعديل نص العقد';
        if ($op === 'restore') {
            $source = $body['fromRevisionId'] ?? '';
            $prior = $this->revision($a, $source);
            $req['doc'] = $prior['doc'];
            $req['sourceSha'] = $prior['content_sha'];
            $summary =
                'استعادة المراجعة ' . $prior['ordinal'] . ' · ' . self::noteText($body['reason'] ?? '', 320);
        } elseif ($op === 'insertLibrary') {
            $library = $body['libraryId'] ?? '';
            P::require(is_string($library) && $library !== '' && is_string($body['afterUid'] ?? ''));
            $req['office'] = $this->o;
            $req['libraryId'] = $library;
            $req['afterUid'] = $body['afterUid'] ?? null;
            if (!str_starts_with($library, 'lib.')) {
                $req['release'] = $this->published($library, 'clause');
            }
            $summary = 'إدراج بند من المكتبة';
        } elseif ($op === 'bind') {
            $req['entries'] = $body['entries'] ?? null;
            $req['clear'] = $body['clear'] ?? [];
        } else {
            $req['doc'] = $body;
        }
        $result = Db::rules($op, $req);
        $different = $a['content_sha'] !== $result['sha'];
        if ($different) {
            Money::guardBasis($this->db, $a, $result['doc']);
            $rev = Db::id('r');
            $ord = $a['head_no'] + 1;
            if (!$source) {
                $labels = [];
                foreach ($result['doc']['fields'] as $n => $f) {
                    if ($f['value'] !== $a['doc']['fields'][$n]['value']) {
                        $labels[] = $f['labels']['ar'];
                    }
                }
                if ($labels) {
                    $summary = 'تحديث ' . implode('، ', array_slice($labels, 0, 4));
                }
            }
            $this->insertRevision($did, $aid, $rev, $ord, $result, $summary, $source);
            $rows = $this->db
                ->q(
                    "UPDATE acts SET head_id=?,head_no=?,state_version=state_version+1 WHERE act_id=? AND head_id=? AND editorial_state='draft'",
                    [$rev, $ord, $aid, $a['head_id']],
                )
                ->rowCount();
            P::require($rows === 1, 'تغيّر الإصدار. لم نكتب شيئًا.', 'ETAG_STALE', 412);
            $a = $this->act($did);
        }
        return [
            'actId' => $aid,
            'revisionId' => $a['head_id'],
            'ordinal' => $a['head_no'],
            'contentSha256' => $a['content_sha'],
            'changed' => $different,
            'inserted' => $result['inserted'] ?? null,
            'etag' => $this->tag($a),
            'stateVersion' => $a['state_version'],
        ];
    }
    private static function noteText(mixed $text, int $max): string
    {
        P::require(
            is_string($text) && trim($text) !== '' && mb_strlen($text) <= $max && !str_contains($text, "\0"),
            'اكتب نصًا صالحًا ضمن الحدّ المسموح.',
        );
        return trim($text);
    }
    private function addNote(array $a, string $content, ?string $clause): string
    {
        $id = Db::id('c');
        $this->db->q(
            'INSERT INTO comments(office_id,act_id,revision_id,comment_id,actor_id,clause_id,content,created_at) VALUES(?,?,?,?,?,?,?,coalesce(?::timestamptz,now()))',
            [$this->o, $a['act_id'], $a['head_id'], $id, $this->m, $clause, $content, $this->seedTime],
        );
        return $id;
    }
    private function comment(array $d, array $body): array
    {
        $a = $this->act($d['dossier_id']);
        $this->pinned($a, $body);
        $clause = $body['clauseId'] ?? null;
        P::require(
            $clause === null || in_array($clause, array_column($a['doc']['clauses'], 'uid'), true),
            'اختر بندًا موجودًا.',
        );
        $id = $this->addNote($a, self::noteText($body['body'] ?? '', 1800), $clause);
        $this->event($d['dossier_id'], 'CommentAdded', ['revision' => $a['head_no'], 'clause' => $clause]);
        return ['id' => $id];
    }
    private function review(array $d, array $data): array
    {
        $did = $d['dossier_id'];
        $a = $this->act($did);
        $this->pinned($a, $data);
        $action = $data['action'] ?? '';
        $flow = [
            'submit' => ['draft', 'writer', 'review', 'Submitted'],
            'return' => ['review', 'reviewer', 'draft', 'Returned'],
            'approve' => ['review', 'reviewer', 'approved', 'Approved'],
            'reopen' => ['approved', 'reviewer', 'draft', 'Reopened'],
        ];
        P::require(is_string($action) && isset($flow[$action]));
        [$from, $who, $to, $event] = $flow[$action];
        P::require(
            $this->role === $who && ($action !== 'approve' || $a['author_id'] !== $this->m),
            'هذا القرار يتطلب مراجعًا مستقلًا.',
            'ROLE_REQUIRED',
            403,
        );
        P::require(
            $a['editorial_state'] === $from &&
                $a['state_version'] === ($data['expectedStateVersion'] ?? null),
            'تغيرت حالة المراجعة. حدّث الملف.',
            'STALE_STATE',
            409,
        );
        $note = null;
        if ($action === 'approve') {
            P::require(
                !$this->db->val('SELECT true FROM revisions WHERE act_id=? AND author_id=? LIMIT 1', [
                    $a['act_id'],
                    $this->m,
                ]),
                'لا يستطيع مَن شارك في تحرير العقد اعتماده.',
                'SEPARATION_REQUIRED',
                403,
            );
        }
        if (in_array($action, ['return', 'reopen'])) {
            $note = self::noteText($data['reason'] ?? '', 680);
            $this->addNote($a, ($action === 'return' ? 'سبب الإعادة: ' : 'سبب إعادة الفتح: ') . $note, null);
        } else {
            $check = $this->validateDoc($a, $did);
            if (!$check['ready']) {
                throw new P(
                    422,
                    'NOT_READY',
                    'أكمل البيانات والوثائق المطلوبة قبل المراجعة.',
                    $check['errors'],
                );
            }
        }
        $id = Db::id('decision');
        if (in_array($action, ['approve', 'return'])) {
            $this->db->q(
                'INSERT INTO reviews(office_id,act_id,revision_id,review_id,content_sha,reviewer_id,decision,rules_sha,created_at) VALUES(?,?,?,?,?,?,?,?,coalesce(?::timestamptz,now()))',
                [
                    $this->o,
                    $a['act_id'],
                    $a['head_id'],
                    $id,
                    $a['content_sha'],
                    $this->m,
                    $action,
                    Db::rules('meta')['renderer'],
                    $this->seedTime,
                ],
            );
        }
        $this->db->q(
            'UPDATE acts SET editorial_state=?,state_version=state_version+1,review_note=? WHERE act_id=?',
            [$to, $note, $a['act_id']],
        );
        $this->event($did, $event, [
            'revision' => $a['head_no'],
            'sha' => $a['content_sha'],
            'decision' => $id,
            'checks' => array_column($this->activeChecks($a, $d['generation']), 'id'),
            'evidence' => array_column($this->proofs($did), 'sha', 'key'),
        ]);
        return ['id' => $id, 'state' => $to];
    }
}
