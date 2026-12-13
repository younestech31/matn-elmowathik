<?php
namespace App\Services;
/** Optional LOCAL, administrator-selected ClamAV daemon, never a URL or a command from HTTP.
 * A protocol success does not establish safety. This kit is not suitable for unknown sources.
 */
final class ScanGate
{
    public static function configured(): bool
    {
        return (string) getenv('AX_SCAN_SOCKET') !== '';
    }
    private static function unavailable(): never
    {
        throw new Problem(
            503,
            'ARC_AV_OFFLINE',
            'لم يكتمل فحص الملف محليًا. لم يُحفظ الأصل. راجع مسؤول المختبر.',
        );
    }
    private static function writeAll($stream, string $data, int $until): void
    {
        while ($data !== '') {
            if (hrtime(true) > $until) {
                self::unavailable();
            }
            $n = @fwrite($stream, $data);
            if (!$n) {
                self::unavailable();
            }
            $data = substr($data, $n);
        }
    }
    public static function check(string $bytes): void
    {
        if (!self::configured()) {
            return;
        }
        $path = (string) getenv('AX_SCAN_SOCKET');
        if (getenv('AX_ALLOW_FILES') !== '1' || !str_starts_with($path, '/') || @filetype($path) !== 'socket') {
            self::unavailable();
        }
        $until = hrtime(true) + 4500000000;
        $s = @stream_socket_client('unix://' . $path, $err, $msg, 1.0);
        if (!$s) {
            self::unavailable();
        }
        try {
            stream_set_timeout($s, 2);
            self::writeAll($s, "zINSTREAM\0", $until);
            for ($i = 0; $i < strlen($bytes); $i += 32768) {
                $chunk = substr($bytes, $i, 32768);
                self::writeAll($s, pack('N', strlen($chunk)) . $chunk, $until);
            }
            self::writeAll($s, pack('N', 0), $until);
            $answer = '';
            while (!str_contains($answer, "\0") && strlen($answer) < 768) {
                $v = @fread($s, 768 - strlen($answer));
                if ($v === false || $v === '' || hrtime(true) > $until) {
                    self::unavailable();
                }
                $answer .= $v;
            }
            if (str_ends_with($answer, " FOUND\0")) {
                throw new Problem(422, 'ARC_AV_BLOCK', 'رفض الفاحص المحلي هذا الملف. لم يُحفظ الأصل.');
            }
            if ($answer !== "stream: OK\0") {
                self::unavailable();
            }
        } finally {
            fclose($s);
        }
    }
}
