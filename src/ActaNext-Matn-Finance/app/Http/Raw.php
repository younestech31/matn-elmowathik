<?php
namespace App\Http;
use App\Services\Problem;
/** Validate grammar first, then walk tokens BEFORE decoding a JSON object to a PHP array.
 * Preserves duplicate detection even for escaped key names. Only integer JSON numbers; money is text. */
final class Raw
{
    public static function parse(string $s, int $cap): array
    {
        $fail = static fn() => throw new Problem(400, 'BAD_JSON', 'أرسل كائن JSON صحيحًا دون مفاتيح مكرّرة.');
        if (strlen($s) > $cap) {
            throw new Problem(413, 'TOO_BIG', 'حجم الطلب أكبر من المسموح.');
        }
        if (!json_validate($s, 48) || !str_starts_with(ltrim($s), '{')) {
            $fail();
        }
        $stack = [];
        $n = strlen($s);
        for ($i = 0; $i < $n; $i++) {
            $c = $s[$i];
            if ($c === '"') {
                $start = $i;
                while ($s[++$i] !== '"') {
                    if ($s[$i] === '\\') {
                        $i++;
                    }
                }
                $end = $i + 1;
                while ($end < $n && str_contains(" \t\r\n", $s[$end])) {
                    $end++;
                }
                if ($end < $n && $s[$end] === ':') {
                    $key = json_decode(substr($s, $start, $i - $start + 1));
                    $idx = count($stack) - 1;
                    if (!preg_match('/^[A-Za-z][A-Za-z0-9_.-]{0,79}$/D', $key) || isset($stack[$idx][$key])) {
                        $fail();
                    }
                    $stack[$idx][$key] = true;
                }
            } elseif ($c === '{') {
                $stack[] = [];
            } elseif ($c === '}') {
                array_pop($stack);
            } elseif (str_contains('-0123456789', $c)) {
                $k = strspn($s, '0123456789eE.+-', $i);
                $q = substr($s, $i, $k);
                if ($q === '-0' || strpbrk($q, 'eE.+') !== false || abs((int) $q) > 9007199254740991) {
                    $fail();
                }
                $i += $k - 1;
            }
        }
        $obj = json_decode($s, false, 48, JSON_THROW_ON_ERROR);
        $convert = function ($v) use (&$convert, $fail) {
            if (is_object($v)) {
                if (!get_object_vars($v)) {
                    $fail();
                }
                return array_map($convert, get_object_vars($v));
            }
            if (is_array($v)) {
                return array_map($convert, $v);
            }
            if (is_string($v)) {
                if (str_contains($v, "\x00")) {
                    $fail();
                }
            }
            return $v;
        };
        if (!get_object_vars($obj)) {
            return [];
        }
        return $convert($obj);
    }
}
