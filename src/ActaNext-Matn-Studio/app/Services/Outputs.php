<?php
namespace App\Services;
use App\Services\Problem as P;
trait Outputs
{
    private function render(array $d, array $data): array
    {
        $did = $d['dossier_id'];
        $a = $this->act($did);
        $r = $this->revision($a, $data['revisionId'] ?? '');
        P::require(
            $r['content_sha'] === ($data['contentSha256'] ?? ''),
            'الإصدار لا يطابق بصمة الطلب.',
            'STALE_PIN',
            409,
        );
        P::require(
            ($data['format'] ?? '') === 'docx' &&
                ($data['locales'] ?? []) === ['ar'] &&
                ($data['purpose'] ?? '') === 'review' &&
                ($data['layoutVersionId'] ?? '') === 'review.ar.v1',
            'يدعم الإصدار التجريبي مسوّدات Word العربية فقط.',
        );
        $result = Db::rules('read', ['doc' => $r['doc'], 'proofs' => []]);
        P::require($result['sha'] === $r['content_sha'], 'عدم تطابق بصمة المراجعة.', 'DIGEST', 409);
        // Proofs gate submission/approval, not an explicitly watermarked internal draft.
        $errors = array_values(
            array_filter(
                $result['validation']['errors'],
                fn($e) => !in_array($e['type'], ['proof', 'verification'], true),
            ),
        );
        if ($errors) {
            throw new P(422, 'NOT_READY', 'أصلح موانع النص قبل تصدير مسودة Word.', $errors);
        }
        $meta = Db::rules('meta');
        $renderer = $meta['renderer'];
        $context = hash(
            'sha256',
            Db::js([
                $this->o,
                $a['act_id'],
                $r['revision_id'],
                $r['content_sha'],
                'ar',
                'review.ar.v1',
                'docx',
                'review',
                $renderer,
            ]),
        );
        $existing = $this->db->val('SELECT job_id FROM render_jobs WHERE context_sha=?', [$context]);
        if ($existing) {
            $this->db->q(
                "UPDATE jobs SET status='pending',attempts=0,member_id=?,error_code=NULL WHERE job_id=? AND status='failed'",
                [$this->m, $existing],
            );
            return $this->jobStatus($existing);
        }
        $j = Db::id('job');
        $this->db->q(
            "INSERT INTO render_jobs(office_id,job_id,act_id,revision_id,content_sha,layout_version_id,renderer_sha,context_sha,locale_key,format,purpose) VALUES(?,?,?,?,?,'review.ar.v1',?,?,'ar','docx','review')",
            [$this->o, $j, $a['act_id'], $r['revision_id'], $r['content_sha'], $renderer, $context],
        );
        $this->db->q("INSERT INTO jobs(office_id,job_id,member_id,status) VALUES(?,?,?,'pending')", [
            $this->o,
            $j,
            $this->m,
        ]);
        $this->event($did, 'RenderQueued', ['revision' => $r['ordinal'], 'job' => $j]);
        return ['id' => $j, 'state' => 'pending'];
    }
    private function outputList(string $aid): array
    {
        return $this->db->all(
            'SELECT j.job_id AS id,j.status AS state,j.created_at AS at,j.member_id AS actor,r.ordinal,a.artifact_id AS artifact,a.bytes_sha AS sha FROM jobs j JOIN render_jobs k USING(office_id,job_id) JOIN revisions r USING(office_id,act_id,revision_id) LEFT JOIN artifacts a USING(office_id,job_id) WHERE k.act_id=? ORDER BY j.created_at DESC',
            [$aid],
        );
    }
    private function jobStatus(string $job): array
    {
        return P::found(
            $this->db->one(
                'SELECT j.job_id AS id,j.status AS state,j.error_code AS code,a.artifact_id AS "resultId",a.bytes_sha AS digest FROM jobs j LEFT JOIN artifacts a USING(office_id,job_id) WHERE j.job_id=?',
                [$job],
            ),
        );
    }
    private function artifact(string $artifact): array
    {
        $v = P::found(
            $this->db->one(
                "SELECT a.bytes_sha AS sha,encode(a.contents,'base64') AS data,d.intake_ref AS ref,r.ordinal FROM artifacts a JOIN render_jobs j USING(office_id,job_id) JOIN revisions r USING(office_id,act_id,revision_id) JOIN acts c USING(office_id,act_id) JOIN dossiers d USING(office_id,dossier_id) WHERE artifact_id=?",
                [$artifact],
            ),
        );
        return [
            'binary' => $v + [
                'media' => 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                'label' => $v['ref'] . '-r' . $v['ordinal'] . '.docx',
            ],
        ];
    }
}
