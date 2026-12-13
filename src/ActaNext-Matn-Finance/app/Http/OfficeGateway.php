<?php
namespace App\Http;
use App\Services\{Db, Problem, Sessions, Office};
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;
final class OfficeGateway
{
    public function __invoke(Request $r): Response
    {
        $op = $r->route()->getName();
        $trace = Db::id('cmd');
        $headers = [
            'Cache-Control' => 'private, no-store',
            'X-Content-Type-Options' => 'nosniff',
            'X-Command-Id' => $trace,
            'X-Trace-Id' => $trace,
            'Referrer-Policy' => 'no-referrer',
        ];
        try {
            $args = $r->route()->parameters();
            foreach ($args as $v) {
                Problem::require((bool) preg_match('/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/D', $v));
            }
            $body = [];
            if (!in_array($r->method(), ['GET', 'DELETE', 'HEAD'])) {
                Problem::require($r->isJson(), 'المطلوب بيانات JSON.', 'BAD_MEDIA', 400);
                $body = Raw::parse($r->getContent(), $op === 'attach' ? 2950000 : 2200000);
                foreach (
                    [
                        'member',
                        'fromRevisionId',
                        'id',
                        'revisionId',
                        'contentSha256',
                        'clauseId',
                        'key',
                        'templateVersionId',
                        'body',
                        'action',
                        'reason',
                    ]
                    as $f
                ) {
                    if (isset($body[$f])) {
                        Problem::require(is_string($body[$f]));
                    }
                }
                foreach (
                    [
                        'office',
                        'actor',
                        'memberId',
                        'officeId',
                        'duty',
                        'actorId',
                        'authorId',
                        'tenant',
                        'author',
                    ]
                    as $f
                ) {
                    Problem::require(
                        !array_key_exists($f, $body),
                        'لا يُرسل نطاق المكتب أو هوية المنفّذ مع الطلب.',
                    );
                }
            }
            $token = (string) $r->bearerToken();
            $db = new Db();
            $s = new Sessions($db);
            if ($op === 'session') {
                $value = $s->choices() + ['allowFiles' => getenv('AX_ALLOW_FILES') === '1'];
            } elseif ($op === 'login') {
                $value = $s->login($body);
            } elseif ($op === 'logout') {
                $value = $s->logout($token);
            } else {
                $value = $db->tx(function () use ($r, $db, $s, $op, $token, $body, $args, &$headers) {
                    if (
                        $r->isMethodSafe() ||
                        in_array($op, ['validate', 'moneyWords', 'moneyRegister'], true)
                    ) {
                        $db->q('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY');
                    }
                    $actor = $s->actor($token);
                    $office = new Office($db, $actor);
                    if ($op === 'types') {
                        return [
                            'items' => $db->all(
                                'SELECT type_version_id AS id, type_key AS key,version_no AS version,requirements FROM type_versions',
                            ),
                        ];
                    }
                    if ($op === 'templates') {
                        return [
                            'items' => $db->all(
                                'SELECT template_version_id AS id,template_id AS key,semver AS version,source_sha AS sha FROM template_versions WHERE type_version_id=?',
                                [$args['typeId']],
                            ),
                        ];
                    }
                    if ($op === 'attach' && ($body['sample'] ?? false) !== true) {
                        Problem::require(
                            getenv('AX_ALLOW_FILES') === '1',
                            'تستعمل هذه البيئة العينات المصطنعة فقط.',
                            'FILES_DISABLED',
                            403,
                        );
                    }
                    $receipt = $office->invoke(
                        $op,
                        $args,
                        $body,
                        (string) $r->header('If-Match'),
                        (string) $r->header('Idempotency-Key'),
                    );
                    if ($office->commandId()) {
                        $headers['X-Command-Id'] = $office->commandId();
                    }
                    return $receipt;
                });
            }
            if ($op === 'document') {
                $headers += [
                    'ETag' => $value['etag'],
                    'X-Revision-Id' => $value['rev'],
                    'X-Content-SHA256' => $value['sha'],
                ];
                $value = $value['cdm'];
            }
            if (isset($value['binary'])) {
                $b = $value['binary'];
                $raw = base64_decode($b['data'], true);
                Problem::require(
                    $raw !== false && hash('sha256', $raw) === $b['sha'],
                    'تعذّر التحقّق من الملف.',
                    'BAD_BYTES',
                    409,
                );
                $headers += [
                    'Content-Type' => $b['media'],
                    'Content-Disposition' => "attachment; filename*=UTF-8''" . rawurlencode($b['label']),
                    'X-Bytes-SHA256' => $b['sha'],
                    'Content-Security-Policy' => "sandbox; default-src 'none'",
                ];
                return response($raw, 200, $headers);
            }
            return response()->json(
                $value,
                Office::status($op),
                $headers,
                JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES,
            );
        } catch (Problem $e) {
            return response()->json(
                [
                    'code' => $e->reason,
                    'message' => $e->getMessage(),
                    'fields' => $e->fields,
                    'trace' => $trace,
                ],
                $e->status,
                $headers,
                JSON_UNESCAPED_UNICODE,
            );
        } catch (\Throwable $e) {
            error_log(
                'ActaNext ' .
                    $trace .
                    ' ' .
                    $op .
                    ' ' .
                    get_class($e) .
                    ' ' .
                    $e->getCode() .
                    ' ' .
                    basename($e->getFile()) .
                    ':' .
                    $e->getLine(),
            );
            return response()->json(
                [
                    'code' => 'TRANSIENT',
                    'message' => 'تعذّر إتمام الطلب الآن. جرّب من جديد بنفس مفتاح العملية.',
                    'trace' => $trace,
                ],
                503,
                $headers,
                JSON_UNESCAPED_UNICODE,
            );
        }
    }
}
