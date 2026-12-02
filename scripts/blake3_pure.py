"""Small, dependency-free BLAKE3 implementation.

Only the unkeyed hash mode with a 32-byte output is needed for Cloudflare
Pages asset keys. The implementation follows the BLAKE3 reference algorithm:

    https://github.com/BLAKE3-team/BLAKE3/blob/master/reference_impl/reference_impl.rs

It is not intended to be a general-purpose cryptographic library. For this
site's small static files it is fast enough, and it avoids requiring a native
BLAKE3 package or the ``b3sum`` binary on Termux.
"""

from __future__ import annotations

from typing import List, Sequence

_MASK = 0xFFFFFFFF
_OUT_LEN = 32
_BLOCK_LEN = 64
_CHUNK_LEN = 1024

_CHUNK_START = 1 << 0
_CHUNK_END = 1 << 1
_PARENT = 1 << 2
_ROOT = 1 << 3

_IV = (
    0x6A09E667,
    0xBB67AE85,
    0x3C6EF372,
    0xA54FF53A,
    0x510E527F,
    0x9B05688C,
    0x1F83D9AB,
    0x5BE0CD19,
)

_MSG_PERMUTATION = (2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8)


def _rotr(value: int, count: int) -> int:
    return ((value >> count) | (value << (32 - count))) & _MASK


def _g(
    state: List[int],
    a: int,
    b: int,
    c: int,
    d: int,
    mx: int,
    my: int,
) -> None:
    state[a] = (state[a] + state[b] + mx) & _MASK
    state[d] = _rotr(state[d] ^ state[a], 16)
    state[c] = (state[c] + state[d]) & _MASK
    state[b] = _rotr(state[b] ^ state[c], 12)
    state[a] = (state[a] + state[b] + my) & _MASK
    state[d] = _rotr(state[d] ^ state[a], 8)
    state[c] = (state[c] + state[d]) & _MASK
    state[b] = _rotr(state[b] ^ state[c], 7)


def _round(state: List[int], block: Sequence[int]) -> None:
    _g(state, 0, 4, 8, 12, block[0], block[1])
    _g(state, 1, 5, 9, 13, block[2], block[3])
    _g(state, 2, 6, 10, 14, block[4], block[5])
    _g(state, 3, 7, 11, 15, block[6], block[7])
    _g(state, 0, 5, 10, 15, block[8], block[9])
    _g(state, 1, 6, 11, 12, block[10], block[11])
    _g(state, 2, 7, 8, 13, block[12], block[13])
    _g(state, 3, 4, 9, 14, block[14], block[15])


def _permute(block: Sequence[int]) -> List[int]:
    return [block[_MSG_PERMUTATION[i]] for i in range(16)]


def _compress(
    chaining_value: Sequence[int],
    block_words: Sequence[int],
    counter: int,
    block_len: int,
    flags: int,
) -> List[int]:
    state = [
        chaining_value[0],
        chaining_value[1],
        chaining_value[2],
        chaining_value[3],
        chaining_value[4],
        chaining_value[5],
        chaining_value[6],
        chaining_value[7],
        _IV[0],
        _IV[1],
        _IV[2],
        _IV[3],
        counter & _MASK,
        (counter >> 32) & _MASK,
        block_len,
        flags,
    ]

    block = list(block_words)
    for round_index in range(7):
        _round(state, block)
        if round_index != 6:
            block = _permute(block)

    for i in range(8):
        state[i] ^= state[i + 8]
        state[i + 8] ^= chaining_value[i]

    return state


def _words_from_le_bytes(data: bytes) -> List[int]:
    if len(data) % 4:
        raise ValueError("data length must be a multiple of 4")
    return [
        int.from_bytes(data[i : i + 4], "little")
        for i in range(0, len(data), 4)
    ]


def _words_to_le_bytes(words: Sequence[int]) -> bytes:
    return b"".join(word.to_bytes(4, "little") for word in words)


class _ChunkState:
    def __init__(self, key_words: Sequence[int], chunk_counter: int) -> None:
        self.chaining_value = list(key_words[:8])
        self.chunk_counter = chunk_counter
        self.block = bytearray()
        self.blocks_compressed = 0

    def update(self, data: bytes) -> None:
        cursor = 0
        while cursor < len(data):
            if len(self.block) == _BLOCK_LEN:
                block_words = _words_from_le_bytes(self.block)
                flags = _CHUNK_START if self.blocks_compressed == 0 else 0
                self.chaining_value = _compress(
                    self.chaining_value,
                    block_words,
                    self.chunk_counter,
                    _BLOCK_LEN,
                    flags,
                )[:8]
                self.blocks_compressed += 1
                self.block.clear()

            take = min(_BLOCK_LEN - len(self.block), len(data) - cursor)
            self.block.extend(data[cursor : cursor + take])
            cursor += take

    def output(self, flags: int) -> List[int]:
        padded = bytes(self.block) + b"\x00" * (_BLOCK_LEN - len(self.block))
        block_words = _words_from_le_bytes(padded)
        start_flag = _CHUNK_START if self.blocks_compressed == 0 else 0
        return _compress(
            self.chaining_value,
            block_words,
            self.chunk_counter,
            len(self.block),
            flags | start_flag | _CHUNK_END,
        )


def _chunk_output(
    data: bytes,
    key_words: Sequence[int],
    chunk_counter: int,
    root: bool = False,
) -> List[int]:
    state = _ChunkState(key_words, chunk_counter)
    state.update(data)
    return state.output(_ROOT if root else 0)


def _parent_output(
    left_child_cv: Sequence[int],
    right_child_cv: Sequence[int],
    key_words: Sequence[int],
    flags: int,
) -> List[int]:
    block_words = list(left_child_cv) + list(right_child_cv)
    return _compress(
        key_words,
        block_words,
        0,
        _BLOCK_LEN,
        _PARENT | flags,
    )


def _left_subtree_len(data_len: int) -> int:
    chunk_count = (data_len + _CHUNK_LEN - 1) // _CHUNK_LEN
    left_chunk_count = 1 << ((chunk_count - 1).bit_length() - 1)
    return left_chunk_count * _CHUNK_LEN


def _subtree_cv(
    data: bytes,
    key_words: Sequence[int],
    first_chunk_counter: int,
) -> List[int]:
    if len(data) <= _CHUNK_LEN:
        return _chunk_output(data, key_words, first_chunk_counter)[:8]

    split = _left_subtree_len(len(data))
    left_cv = _subtree_cv(data[:split], key_words, first_chunk_counter)
    right_cv = _subtree_cv(
        data[split:],
        key_words,
        first_chunk_counter + split // _CHUNK_LEN,
    )
    return _parent_output(left_cv, right_cv, key_words, 0)[:8]


def _root_output(
    data: bytes,
    key_words: Sequence[int],
    first_chunk_counter: int = 0,
) -> List[int]:
    if len(data) <= _CHUNK_LEN:
        return _chunk_output(data, key_words, first_chunk_counter, root=True)

    split = _left_subtree_len(len(data))
    left_cv = _subtree_cv(data[:split], key_words, first_chunk_counter)
    right_cv = _subtree_cv(
        data[split:],
        key_words,
        first_chunk_counter + split // _CHUNK_LEN,
    )
    return _parent_output(left_cv, right_cv, key_words, _ROOT)


def blake3(data: bytes) -> bytes:
    """Return the 32-byte BLAKE3 hash of ``data``."""

    output = _root_output(bytes(data), _IV)
    return _words_to_le_bytes(output[:8])


def blake3_hex(data: bytes) -> str:
    """Return the lowercase hexadecimal BLAKE3 hash of ``data``."""

    return blake3(data).hex()


__all__ = ["blake3", "blake3_hex"]
