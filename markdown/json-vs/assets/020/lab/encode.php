<?php
// JSON Lines in; keys sorted recursively, then json_encode() with its defaults.
function sorted_keys(mixed $value): mixed
{
    if ($value instanceof stdClass) {
        $map = get_object_vars($value);
        ksort($map, SORT_STRING);

        return (object) array_map('sorted_keys', $map);
    }

    return is_array($value) ? array_map('sorted_keys', $value) : $value;
}

while (($line = fgets(STDIN)) !== false) {
    echo json_encode(sorted_keys(json_decode($line))), "\n";
}
