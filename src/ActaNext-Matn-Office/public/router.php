<?php
$path = explode('?', $_SERVER['REQUEST_URI'], 2)[0];
if (
    preg_match('~^/desk/(assets/)?[a-zA-Z0-9_.-]+\.(jpg|png|svg|css|js|woff2|ico)$~D', $path) &&
    is_file(__DIR__ . $path)
) {
    return false;
}
require __DIR__ . '/index.php';
