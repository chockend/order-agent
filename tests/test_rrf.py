from rag import rrf_fuse


def test_dual_hit_beats_single_rank1():
    list1 = [{"id": "POL-01"}, {"id": "POL-02"}]
    list2 = [{"id": "POL-03"}, {"id": "POL-02"}]

    result = rrf_fuse([list1, list2])
    ids = [item["id"] for item in result]

    # 两路都排第 2（2/62），应该反超单路第 1（1/61），并且不能重复出现
    assert ids[0] == "POL-02"
    assert len(ids) == len(set(ids))

def test_top_k_truncation():
    # 造一个装着 4 个 {"id": ...} 字典的列表 docs
    # 注意 ranked_lists 是列表套列表，传单路也要包成 [docs]
    # 分别测默认 top_k（长度 3）和传 top_k=1（长度 1）
    docs = [{"id": "POL-01"},{"id": "POL-02"},{"id": "POL-03"},{"id": "POL-04"}]
    result = rrf_fuse([docs])

    assert len(result) == 3
    res_one = rrf_fuse([docs],top_k=1)
    assert len(res_one) == 1


def test_empty_input():
    assert rrf_fuse([]) == []
    # 再补一行，测 [[], []]
    assert rrf_fuse([[],[]]) == []

def test_fewer_than_top_k():
    # 只造 2 条数据，用默认 top_k=3 调用
    # 断言返回长度 == 2
    docs = [{"id": "POL-01"},{"id": "POL-02"}]
    result = rrf_fuse([docs])

    assert len(result) == 2

def test_single_list_order():
    # 造三条有序数据（比如 id 分别是 "A"、"B"、"C"）
    # 像你第一条那样把返回的 id 拎成列表，断言顺序还是 ["A", "B", "C"]
    docs = [{"id": "A"},{"id": "B"},{"id": "C"}]
    result = rrf_fuse([docs])

    ids = [item["id"] for item in result]

    assert ids == ["A","B","C"]