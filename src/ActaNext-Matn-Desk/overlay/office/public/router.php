<?php
$path = explode('?', $_SERVER['REQUEST_URI'], 2)[0];
// Pre-built, isolated tool pages only. Never serve an uploaded path.
if ($path === '/desk-tools/press.html' || $path === '/desk-tools/check.html') {
    $page = __DIR__ . $path;
    if (!is_file($page)) { http_response_code(404); exit; }
    header('Content-Type: text/html; charset=UTF-8');
    header('Cache-Control: no-store');
    header('Referrer-Policy: no-referrer');
    header('X-Content-Type-Options: nosniff');
    readfile($page);
    return true;
}
if (
    preg_match('~^/desk/(assets/)?[a-zA-Z0-9_.-]+\.(jpg|png|svg|css|js|woff2|ico)$~D', $path) &&
    is_file(__DIR__ . $path)
) {
    return false;
}
require __DIR__ . '/index.php';
