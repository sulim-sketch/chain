from pathlib import Path

import pandas as pd

from supply_chain_circuit_finder.circuits import CircuitConfig, load_contract_edges, build_circuit_lines


def test_builds_three_and_four_node_lines(tmp_path: Path) -> None:
    input_csv = tmp_path / "contracts.csv"
    pd.DataFrame(
        [
            {"id": 1, "corp_name": "A", "cp_refined": "B", "contract_amount": 100, "disclosure_date": "2026-01-01", "cp_type": "KOSPI"},
            {"id": 2, "corp_name": "B", "cp_refined": "G", "contract_amount": 200, "disclosure_date": "2026-01-02", "cp_type": "KOSDAQ"},
            {"id": 3, "corp_name": "A", "cp_refined": "C", "contract_amount": 300, "disclosure_date": "2026-01-03", "cp_type": "비상장"},
            {"id": 4, "corp_name": "C", "cp_refined": "D", "contract_amount": 400, "disclosure_date": "2026-01-04", "cp_type": "KOSPI"},
            {"id": 5, "corp_name": "D", "cp_refined": "G", "contract_amount": 500, "disclosure_date": "2026-01-05", "cp_type": "KOSDAQ"},
            {"id": 6, "corp_name": "A", "cp_refined": "A", "contract_amount": 900, "disclosure_date": "2026-01-06", "cp_type": "KOSPI"},
        ]
    ).to_csv(input_csv, index=False)

    config = CircuitConfig(min_nodes=3, max_nodes=4)
    edges = load_contract_edges(input_csv, config)
    lines = build_circuit_lines(edges, config, hot_companies={"G"})

    assert "A -> B -> G" in set(lines["line"])
    assert "A -> C -> D -> G" in set(lines["line"])
    assert not any("A -> A" in line for line in lines["line"])
    assert lines.iloc[0]["hot_company_count"] >= 1
    assert lines["circuit_id"].is_unique
    assert lines["circuit_id"].str.startswith("SCF-").all()
