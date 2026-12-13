<?php
namespace App\Services;
use App\Services\Problem as P;

/** Content is office-scoped, while a snapshot instantiated in a dossier needs the dossier's own ACL. */
trait Studio
{
    private function studioCatalog(): array
    {
        $items = $releases = $log = [];
        $rows = $this->db->all(
            'SELECT payload FROM studio_journal ' .
                ($this->role === 'reader' ? "WHERE state='published' " : '') .
                'ORDER BY written_at DESC,seq DESC',
        );
        foreach ($rows as $row) {
            $e = Db::arr($row['payload']);
            if ($e['releaseId']) {
                $releases[] = $e;
            }
            if ($this->role === 'reader') {
                continue;
            }
            $k = $e['id'];
            if (!isset($items[$k]) || $e['seq'] > $items[$k]['seq']) {
                $items[$k] = $e;
            }
            if (count($log) < 120) {
                $e['name'] = $e['recipe']['name'];
                unset($e['recipe']);
                $log[] = $e;
            }
        }
        return ['items' => array_values($items), 'releases' => $releases, 'log' => $log];
    }
    private function published(string $releaseId, string $kind): array
    {
        return Db::arr(
            P::found(
                $this->db->val(
                    "SELECT payload FROM studio_journal WHERE release_id=? AND state='published' AND kind=?",
                    [$releaseId, $kind],
                ),
            ),
        );
    }
    private function templateFor(array $form): ?array
    {
        if (!isset($form['chosen'])) {
            return null;
        }
        $v = $this->published($form['chosen'], 'template');
        P::require($v['recipe']['type'] === $form['type'], 'صنف القالب غير مطابق للعقار.');
        P::require(
            $this->db->val('SELECT source_sha FROM template_versions WHERE template_version_id=?', [
                $form['chosen'],
            ]) === $v['sourceSha'],
            'بصمة القالب لا تطابق الإصدار المنشور.',
            'TEMPLATE_PIN',
            409,
        );
        return $v;
    }
    private function studioWrite(?string $item, array $data): array
    {
        $id = $item ?? Db::id('st');
        $this->db->val('SELECT pg_advisory_xact_lock(hashtextextended(?,29))', [$this->o . '|studio|' . $id]);
        $old = $item
            ? Db::arr(
                P::found(
                    $this->db->val(
                        'SELECT payload FROM studio_journal WHERE item_id=? ORDER BY seq DESC LIMIT 1',
                        [$id],
                    ),
                ),
            )
            : null;
        $result = Db::rules('studioWrite', [
            'studio' => [
                'space' => $this->o,
                'current' => $old,
                'id' => $id,
                'actor' => ['id' => $this->m, 'duty' => $this->role],
                'at' => gmdate('c'),
                'input' => $data,
                'command' => $this->commandId(),
            ],
        ]);
        $e = $result['entry'];
        if ($result['changed']) {
            $this->db->q(
                'INSERT INTO studio_journal(office_id,item_id,seq,actor_id,command_id,state,kind,release_id,event_sha,payload) VALUES(?,?,?,?,?,?,?,?,?,?)',
                [
                    $this->o,
                    $id,
                    $e['seq'],
                    $this->m,
                    $this->commandId(),
                    $e['state'],
                    $e['kind'],
                    $e['releaseId'],
                    $e['eventSha'],
                    Db::js($e),
                ],
            );
            if ($e['kind'] === 'template' && $e['state'] === 'published') {
                $v = $e['releaseId'];
                $this->db->q("INSERT INTO template_versions VALUES(?,?,'sale.v1',?,?,?)", [
                    $this->o,
                    $v,
                    $id,
                    $e['version'],
                    $e['sourceSha'],
                ]);
                foreach ($e['recipe']['clauses'] as $i => $clause) {
                    $this->db->q('INSERT INTO clause_versions VALUES(?,?,?,?,false,?)', [
                        $this->o,
                        $v . '.n' . ($i + 1),
                        $v,
                        $i + 1,
                        hash('sha256', Db::js(self::ordered($clause))),
                    ]);
                }
            }
        }
        return ['changed' => $result['changed']] +
            array_intersect_key(
                $e,
                array_flip(['id', 'kind', 'state', 'seq', 'version', 'eventSha', 'sourceSha', 'releaseId']),
            );
    }
    private function checks(string $act): array
    {
        return $this->db->all(
            'SELECT check_id AS id, target_id AS role, revision_id AS revision,generation,verdict,reason,reviewer_id AS reviewer,created_at AS at,mandate_version_id AS mandate,proof_id AS proof,register_id AS registration FROM mandate_checks WHERE act_id=? ORDER BY sequence_no DESC',
            [$act],
        );
    }
    private function activeChecks(array $a, int $g): array
    {
        $result = [];
        foreach ($this->checks($a['act_id']) as $c) {
            if ($c['revision'] === $a['head_id'] && $c['generation'] === $g && !isset($result[$c['role']])) {
                $result[$c['role']] = $c;
            }
        }
        return $result;
    }
    private function checkMandate(array $d, array $body): array
    {
        $did = $d['dossier_id'];
        $a = $this->act($did);
        $this->guardVersion($d, $body);
        $this->pinned($a, $body);
        P::require($a['editorial_state'] === 'draft', 'فحص السند يسبق إحالة العقد.', 'WRONG_STATE', 409);
        $target = $body['roleId'] ?? null;
        $r =
            array_values(
                array_filter(
                    $a['doc']['roles'],
                    fn($p) => $p['capacity'] === 'representative' && $p['representsRoleId'] === $target,
                ),
            )[0] ?? null;
        P::require((bool) $r, 'لا يوجد تمثيل لهذه الصفة.');
        $previous = $this->activeChecks($a, $d['generation'])[$target] ?? null;
        P::require(
            array_key_exists('priorId', $body) && ($previous['id'] ?? null) === $body['priorId'],
            'سبق اتخاذ قرار آخر على هذا السند.',
            'STALE_CHECK',
            409,
        );
        $verdict = $body['verdict'] ?? null;
        P::require(in_array($verdict, ['verify', 'reject'], true));
        $reason = $verdict === 'reject' ? self::noteText($body['reason'] ?? '', 460) : '';
        $proofs = array_column($this->proofs($did), 'id', 'key');
        if ($verdict === 'verify') {
            $blockers = array_filter(
                $this->validateDoc($a, $did)['errors'],
                fn($v) => $v['type'] !== 'verification',
            );
            P::require(
                !$blockers,
                'أكمل نص المسودة والوثائق وافحص نطاق السند ومدته قبل التأشير.',
                'NOT_READY',
            );
            P::require(
                !$this->db->val('SELECT true FROM revisions WHERE act_id=? AND author_id=? LIMIT 1', [
                    $a['act_id'],
                    $this->m,
                ]),
                'فحص السند يتطلب مراجعًا مستقلًا.',
                'SEPARATION_REQUIRED',
                403,
            );
        }
        $id = Db::id('check');
        $this->db->q(
            'INSERT INTO mandate_checks (office_id,check_id,act_id,dossier_id,revision_id,generation,agent_id,target_id,mandate_version_id,proof_id,register_id,verdict,reviewer_id,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            [
                $this->o,
                $id,
                $a['act_id'],
                $did,
                $a['head_id'],
                $d['generation'],
                $r['id'],
                $target,
                $r['mandateVersionId'],
                $proofs['mandate.' . $target] ?? null,
                $proofs['register.' . $target] ?? null,
                $verdict,
                $this->m,
                $reason,
            ],
        );
        $this->event($did, $verdict === 'verify' ? 'MandateChecked' : 'MandateRejected', [
            'role' => $target,
            'check' => $id,
            'mandate' => $r['mandateVersionId'],
            'sha' => $a['content_sha'],
            'revision' => $a['head_no'],
            'generation' => $d['generation'],
            'evidence' => $proofs['mandate.' . $target] ?? null,
            'register' => $proofs['register.' . $target] ?? null,
            'reasonSha' => hash('sha256', $reason),
        ]);
        return ['id' => $id, 'verdict' => $verdict, 'role' => $target];
    }
    private function evidenceTypes(array $form): array
    {
        $keys = ['sellerId', 'buyerId', 'plan', 'title'];
        foreach ([...$form['sellers'], $form['buyer']] as $i => $p) {
            if (!isset($p['agent'])) {
                continue;
            }
            $id = $i === count($form['sellers']) ? 'buyer' : ($i ? 'seller' . ($i + 1) : 'seller');
            $keys[] = 'mandate.' . $id;
            if ($p['kind'] === 'organization') {
                $keys[] = 'register.' . $id;
            }
        }
        return $keys;
    }
    private function clearOldPowers(string $did, array $before, array $after): void
    {
        if (
            self::ordered([$before['sellers'], $before['buyer']]) ===
            self::ordered([$after['sellers'], $after['buyer']])
        ) {
            return;
        }
        $keys = $this->db->all(
            "DELETE FROM active_evidence WHERE dossier_id=? AND (kind LIKE 'mandate.%' OR kind LIKE 'register.%') RETURNING kind",
            [$did],
        );
        foreach ($keys as $row) {
            $this->event($did, 'EvidenceRemoved', ['kind' => $row['kind'], 'reason' => 'participants']);
        }
    }
}
