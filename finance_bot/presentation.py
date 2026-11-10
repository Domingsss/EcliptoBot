"""Apresentação segura de textos no Telegram, com títulos e blocos legíveis."""
from html import escape


def render(text):
    title, separator, body = text.partition('\n')
    return '<b>' + escape(title) + '</b>' + (separator + escape(body) if separator else '')


def split_text(text, limit=3500):
    """Respeita o limite em unidades UTF-16, inclusive em descrições com emojis."""
    chunks, block, size = [], [], 0
    for line in text.splitlines(keepends=True):
        length = len(line.encode('utf-16-le')) // 2
        if size + length <= limit:
            block.append(line)
            size += length
            continue
        if block:
            chunks.append(''.join(block).rstrip('\n'))
            block, size = [], 0
        for char in line:
            width = len(char.encode('utf-16-le')) // 2
            if size + width > limit:
                chunks.append(''.join(block).rstrip('\n'))
                block, size = [], 0
            block.append(char)
            size += width
    if block:
        chunks.append(''.join(block).rstrip('\n'))
    return [chunk for chunk in chunks if chunk] or ['Sem informações.']
