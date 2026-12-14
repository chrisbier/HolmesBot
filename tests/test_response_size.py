"""Tests for message splitting (response size handling)."""

from holmesbot.holmesbot import HolmesBot


class TestSplitMessage:
    """Test the _split_message static method."""

    def test_short_message_unchanged(self):
        result = HolmesBot._split_message("Hello world")
        assert result == ["Hello world"]

    def test_exact_max_len_unchanged(self):
        msg = "a" * 2000
        result = HolmesBot._split_message(msg, max_len=2000)
        assert result == [msg]

    def test_custom_max_len(self):
        result = HolmesBot._split_message("hello world", max_len=5)
        assert all(len(c) <= 5 for c in result)
        assert "".join(result) == "hello world" or " ".join(result) == "hello world"

    def test_split_at_paragraph(self):
        # Two paragraphs, split at \n\n
        para1 = "a" * 1200
        para2 = "b" * 1200
        msg = f"{para1}\n\n{para2}"
        result = HolmesBot._split_message(msg, max_len=2000)
        assert len(result) == 2
        assert result[0].endswith(para1)
        assert result[1].startswith(para2)

    def test_split_at_newline(self):
        # No paragraph break, but has newlines
        line1 = "a" * 1200
        line2 = "b" * 1200
        msg = f"{line1}\n{line2}"
        result = HolmesBot._split_message(msg, max_len=2000)
        assert len(result) == 2
        assert result[0].endswith(line1)
        assert result[1].startswith(line2)

    def test_split_at_word_boundary(self):
        # No newlines, just words
        words = " ".join(["word"] * 300)  # ~1200 chars
        msg = words + " " + "tail" * 200
        result = HolmesBot._split_message(msg, max_len=1000)
        assert all(len(c) <= 1000 for c in result)
        # Reassembled (with spaces) should contain all original content
        rejoined = " ".join(result)
        assert "word" in rejoined

    def test_hard_cut_no_boundary(self):
        # No spaces, no newlines — must hard-cut
        msg = "x" * 5000
        result = HolmesBot._split_message(msg, max_len=2000)
        assert len(result) == 3
        assert result[0] == "x" * 2000
        assert result[1] == "x" * 2000
        assert result[2] == "x" * 1000

    def test_multiple_paragraphs(self):
        # Multiple paragraphs requiring multiple splits
        paras = ["p" * 1500, "q" * 1500, "r" * 1500]
        msg = "\n\n".join(paras)
        result = HolmesBot._split_message(msg, max_len=2000)
        assert len(result) >= 2
        assert all(len(c) <= 2000 for c in result)
        # All content preserved
        assert "p" * 100 in " ".join(result)
        assert "q" * 100 in " ".join(result)
        assert "r" * 100 in " ".join(result)

    def test_empty_string(self):
        result = HolmesBot._split_message("")
        assert result == []

    def test_no_whitespace_long(self):
        # No boundaries at all — hard cut
        msg = "a" * 100 + "b" * 100 + "c" * 100  # 300 chars, no spaces
        result = HolmesBot._split_message(msg, max_len=250)
        assert all(len(c) <= 250 for c in result)
        assert len(result) == 2

    def test_split_preserves_all_content(self):
        # Ensure no characters are lost
        msg = "hello world " * 500  # 6000 chars
        result = HolmesBot._split_message(msg, max_len=1000)
        # Strip whitespace for comparison (splitting may trim at boundaries)
        original_stripped = msg.replace(" ", "")
        result_stripped = "".join(c.replace(" ", "") for c in result)
        assert original_stripped == result_stripped

    def test_llm_length_response(self):
        # Simulate a typical long LLM response (>2000 chars)
        base = (
            "Quantum computing is a paradigm of computation that leverages "
            "quantum mechanical phenomena such as superposition and entanglement "
            "to perform certain types of calculations more efficiently than "
            "classical computers. Unlike classical bits which are either 0 or 1, "
            "quantum bits (qubits) can exist in a superposition of both states "
            "simultaneously. The key algorithms include Shor's algorithm for "
            "factoring and Grover's algorithm for searching. However, quantum "
            "computers are not universally faster. Current hardware is still in "
            "its infancy with at most a few hundred qubits. Companies like IBM, "
            "Google, and IonQ are racing to achieve fault-tolerant quantum "
            "computing with various hardware approaches including superconducting "
            "circuits, trapped ions, and photonic systems all showing results. "
        )
        # Repeat to ensure > 2000 chars
        response = "Here's a detailed explanation of quantum computing.\n\n"
        response += base + "\n\n" + base + "\n\n" + base
        assert len(response) > 2000, f"Test message must exceed 2000 chars, got {len(response)}"
        result = HolmesBot._split_message(response, max_len=2000)
        assert len(result) > 1
        assert all(len(c) <= 2000 for c in result)
        # All content preserved
        rejoined = " ".join(result)
        assert "quantum" in rejoined
        assert "qubits" in rejoined
        assert "Shor" in rejoined
        assert "IonQ" in rejoined
