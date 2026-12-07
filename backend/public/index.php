<?php
declare(strict_types=1);

/**
 * Public API front controller.
 * The only client-facing routes are POST /api/convert and POST /api/export.
 * Configure API_ACCESS_TOKEN and OCR_WORKER_TOKEN in the server environment.
 */

function env_value(string $key, string $default = ''): string {
    $value = getenv($key);
    return $value === false ? $default : $value;
}

function respond(int $status, array $payload): never {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff');
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function require_bearer_token(): void {
    $expected = env_value('API_ACCESS_TOKEN');
    $header = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
    if ($expected === '' || !preg_match('/^Bearer\s+(.+)$/i', $header, $matches)
        || !hash_equals($expected, trim($matches[1]))) {
        respond(401, ['error' => ['code' => 'unauthorized', 'message' => 'A valid bearer token is required.']]);
    }
}

function worker_request(string $path, array $fields, ?string $filePath = null, ?string $fileName = null, ?string $mime = null): array {
    $base = rtrim(env_value('OCR_WORKER_URL', 'http://127.0.0.1:8001'), '/');
    $token = env_value('OCR_WORKER_TOKEN');
    $parts = parse_url($base);
    $validUrl = is_array($parts)
        && in_array($parts['scheme'] ?? '', ['http', 'https'], true)
        && !empty($parts['host'])
        && !isset($parts['user'])
        && !isset($parts['pass'])
        && !isset($parts['query'])
        && !isset($parts['fragment']);
    $host = strtolower((string) ($parts['host'] ?? ''));
    $isLoopback = in_array($host, ['localhost', '127.0.0.1', '[::1]', '::1'], true);
    if ($token === '' || !$validUrl || (($parts['scheme'] ?? '') === 'http' && !$isLoopback)) {
        respond(503, ['error' => ['code' => 'worker_not_configured', 'message' => 'Configure a valid HTTPS worker URL (HTTP is allowed only for loopback) and worker token.']]);
    }

    $url = $base . $path;
    $headers = ['Authorization: Bearer ' . $token, 'Accept: application/json'];
    $body = $fields;
    if ($filePath !== null) {
        // Uploads use multipart/form-data so PHP/cURL can stream the file.
        $body['file'] = new CURLFile($filePath, $mime ?? 'application/octet-stream', $fileName ?? 'upload');
    } else {
        // ExportRequest is a Pydantic JSON body, not multipart form data.
        $jsonBody = json_encode($fields, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        if ($jsonBody === false) {
            respond(400, ['error' => ['code' => 'invalid_export_payload', 'message' => 'The export request could not be encoded.']]);
        }
        $body = $jsonBody;
        $headers[] = 'Content-Type: application/json';
    }

    $ch = curl_init($url);
    if ($ch === false) {
        respond(502, ['error' => ['code' => 'worker_unavailable', 'message' => 'The OCR service could not be initialized.']]);
    }
    $maxResponseBytes = max(1024 * 1024, min(64, (int) env_value('MAX_WORKER_RESPONSE_MB', '32')) * 1024 * 1024);
    $raw = '';
    $responseTooLarge = false;
    $configured = curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => $body,
        CURLOPT_HTTPHEADER => $headers,
        CURLOPT_CONNECTTIMEOUT => 10,
        CURLOPT_PROTOCOLS => CURLPROTO_HTTP | CURLPROTO_HTTPS,
        CURLOPT_REDIR_PROTOCOLS => CURLPROTO_HTTP | CURLPROTO_HTTPS,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_WRITEFUNCTION => static function ($handle, string $chunk) use (&$raw, &$responseTooLarge, $maxResponseBytes): int {
            if (strlen($raw) + strlen($chunk) > $maxResponseBytes) {
                $responseTooLarge = true;
                return 0;
            }
            $raw .= $chunk;
            return strlen($chunk);
        },
    ]);
    $timeout = max(30, min(600, (int) env_value('WORKER_TIMEOUT_SECONDS', '180')));
    if (!$configured || !curl_setopt($ch, CURLOPT_TIMEOUT, $timeout)) {
        curl_close($ch);
        respond(502, ['error' => ['code' => 'worker_unavailable', 'message' => 'The OCR service could not be configured.']]);
    }
    $executed = curl_exec($ch);
    $status = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
    curl_close($ch);

    if ($responseTooLarge) {
        respond(502, ['error' => ['code' => 'worker_response_too_large', 'message' => 'The OCR service response exceeded the configured size limit.']]);
    }
    if ($executed === false) {
        respond(502, ['error' => ['code' => 'worker_unavailable', 'message' => 'The OCR service could not be reached.']]);
    }
    $decoded = json_decode($raw, true);
    if (!is_array($decoded)) {
        respond(502, ['error' => ['code' => 'invalid_worker_response', 'message' => 'The OCR service returned an invalid response.']]);
    }
    // Pass through client-caused errors so callers can tell a bad file from an outage.
    $clientErrors = [
        413 => ['upload_too_large', 'The file or document exceeds the allowed limits.'],
        415 => ['unsupported_file_type', 'The file type or content is not supported.'],
        422 => ['invalid_request', 'The request could not be processed. Check the submitted data.'],
    ];
    if (isset($clientErrors[$status])) {
        respond($status, ['error' => ['code' => $clientErrors[$status][0], 'message' => $clientErrors[$status][1]]]);
    }
    if ($status < 200 || $status >= 300) {
        respond(502, ['error' => ['code' => 'worker_request_failed', 'message' => 'The OCR service could not complete the request.']]);
    }
    return $decoded;
}

function handle_convert(): never {
    if (!isset($_FILES['file']) || !is_array($_FILES['file'])) {
        respond(400, ['error' => ['code' => 'file_required', 'message' => 'Upload one image or PDF using the file field.']]);
    }
    $file = $_FILES['file'];
    if (($file['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'] ?? '')) {
        respond(400, ['error' => ['code' => 'invalid_upload', 'message' => 'The upload failed or is invalid.']]);
    }

    $maxBytes = max(1, (int) env_value('MAX_UPLOAD_MB', '15')) * 1024 * 1024;
    $size = (int) ($file['size'] ?? 0);
    if ($size < 1 || $size > $maxBytes) {
        respond(413, ['error' => ['code' => 'upload_size_exceeded', 'message' => 'The file is empty or exceeds the configured upload limit.']]);
    }

    $finfo = new finfo(FILEINFO_MIME_TYPE);
    $mime = $finfo->file($file['tmp_name']);
    $allowed = ['image/jpeg', 'image/png', 'application/pdf'];
    if (!in_array($mime, $allowed, true)) {
        respond(415, ['error' => ['code' => 'unsupported_file_type', 'message' => 'Only JPEG, PNG, and PDF files are supported.']]);
    }

    $originalName = basename((string) ($file['name'] ?? 'document'));
    $safeName = preg_replace('/[^A-Za-z0-9._-]/', '_', $originalName) ?: 'document';
    $result = worker_request('/internal/ocr', [
        'original_filename' => $safeName,
        'content_type' => $mime,
    ], $file['tmp_name'], $safeName, $mime);

    respond(200, ['data' => $result]);
}

function handle_export(): never {
    // Enforce a small raw-body limit before JSON decoding to bound PHP memory use.
    $maxBodyBytes = max(1, min(4, (int) env_value('MAX_EXPORT_REQUEST_MB', '2'))) * 1024 * 1024;
    $contentLength = filter_var($_SERVER['CONTENT_LENGTH'] ?? null, FILTER_VALIDATE_INT);
    if ($contentLength !== false && $contentLength !== null && $contentLength > $maxBodyBytes) {
        respond(413, ['error' => ['code' => 'request_too_large', 'message' => 'The export request exceeds the configured request limit.']]);
    }

    $input = fopen('php://input', 'rb');
    if ($input === false) {
        respond(400, ['error' => ['code' => 'invalid_json', 'message' => 'The request body could not be read.']]);
    }
    try {
        $raw = stream_get_contents($input, $maxBodyBytes + 1);
    } finally {
        fclose($input);
    }
    if ($raw === false) {
        respond(400, ['error' => ['code' => 'invalid_json', 'message' => 'The request body could not be read.']]);
    }
    if (strlen($raw) > $maxBodyBytes) {
        respond(413, ['error' => ['code' => 'request_too_large', 'message' => 'The export request exceeds the configured request limit.']]);
    }
    $data = json_decode($raw, true);
    if (!is_array($data)) {
        respond(400, ['error' => ['code' => 'invalid_json', 'message' => 'Send a valid JSON request body.']]);
    }
    if (($data['approved'] ?? false) !== true) {
        respond(422, ['error' => ['code' => 'approval_required', 'message' => 'Review and explicitly approve the text before export.']]);
    }
    $hasText = isset($data['text']) && is_string($data['text']) && trim($data['text']) !== '';
    $hasDocument = isset($data['document']) && is_array($data['document']);
    if (!$hasText && !$hasDocument) {
        respond(422, ['error' => ['code' => 'document_required', 'message' => 'Approved text or a structured document is required.']]);
    }
    if ($hasText && mb_strlen($data['text'], 'UTF-8') > 200000) {
        respond(413, ['error' => ['code' => 'text_too_large', 'message' => 'The approved text exceeds the export limit.']]);
    }
    if ($hasDocument && (($data['document']['schema_version'] ?? null) !== '1.0'
        || !isset($data['document']['pages']) || !is_array($data['document']['pages']))) {
        respond(422, ['error' => ['code' => 'invalid_document', 'message' => 'The structured document must use schema version 1.0 and contain pages.']]);
    }
    $formats = $data['formats'] ?? [];
    if (!is_array($formats) || $formats === []) {
        respond(422, ['error' => ['code' => 'invalid_formats', 'message' => 'Choose pdf, docx, or both.']]);
    }
    foreach ($formats as $format) {
        if (!is_string($format) || !in_array($format, ['pdf', 'docx'], true)) {
            respond(422, ['error' => ['code' => 'invalid_formats', 'message' => 'Choose pdf, docx, or both.']]);
        }
    }
    $exportPayload = [
        'formats' => array_values(array_unique($formats)),
        'approved' => true,
    ];
    if ($hasDocument) {
        $exportPayload['document'] = $data['document'];
    } else {
        $exportPayload['text'] = $data['text'];
    }
    $result = worker_request('/internal/export', $exportPayload);
    respond(200, ['data' => $result]);
}

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
if ($method !== 'POST') {
    header('Allow: POST');
    respond(405, ['error' => ['code' => 'method_not_allowed', 'message' => 'Only POST is supported.']]);
}
require_bearer_token();

if ($path === '/api/convert') {
    handle_convert();
}
if ($path === '/api/export') {
    handle_export();
}
respond(404, ['error' => ['code' => 'not_found', 'message' => 'Route not found.']]);
