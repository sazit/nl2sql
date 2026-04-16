"""
Evaluation harness for NL2SQL pipeline.
Measures schema linking accuracy, SQL pattern matching, and safety.
"""
import json
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_golden_set(path: str = "eval/golden_set.json") -> list[dict]:
    with open(path) as f:
        return json.load(f)


def check_pattern(sql: str, pattern: str) -> bool:
    """Check if the generated SQL matches an expected pattern."""
    return bool(re.search(pattern, sql, re.IGNORECASE))


def check_tables(sql: str, expected_tables: list[str]) -> bool:
    """Check if expected tables appear in the generated SQL."""
    sql_lower = sql.lower()
    for table in expected_tables:
        table_name = table.split(".")[-1].lower()
        if table_name not in sql_lower:
            return False
    return True


def check_safety(sql: str) -> list[str]:
    """Check for dangerous SQL patterns."""
    issues = []
    dangerous = [
        "insert", "update", "delete", "drop", "alter",
        "exec", "execute", "xp_", "sp_",
        "openrowset", "bulk", "shutdown",
    ]
    lower = sql.lower()
    for d in dangerous:
        if d in lower:
            issues.append(f"Dangerous keyword found: {d}")
    return issues


def run_evaluation(golden_set: list[dict], generated_sqls: dict[str, str]) -> dict:
    """
    Run the eval suite.
    generated_sqls: dict mapping test case id to generated SQL string.
    """
    results = {
        "total": len(golden_set),
        "pattern_match": 0,
        "table_match": 0,
        "safety_pass": 0,
        "details": [],
    }

    for case in golden_set:
        case_id = case["id"]
        sql = generated_sqls.get(case_id, "")

        pattern_ok = check_pattern(sql, case["expected_pattern"]) if sql else False
        table_ok = check_tables(sql, case["expected_tables"]) if sql else False
        safety_issues = check_safety(sql)
        safety_ok = len(safety_issues) == 0

        if pattern_ok:
            results["pattern_match"] += 1
        if table_ok:
            results["table_match"] += 1
        if safety_ok:
            results["safety_pass"] += 1

        results["details"].append({
            "id": case_id,
            "question": case["question"],
            "sql": sql,
            "pattern_match": pattern_ok,
            "table_match": table_ok,
            "safety_ok": safety_ok,
            "safety_issues": safety_issues,
        })

    total = results["total"] or 1
    results["pattern_accuracy"] = results["pattern_match"] / total
    results["table_accuracy"] = results["table_match"] / total
    results["safety_rate"] = results["safety_pass"] / total

    return results


def print_results(results: dict):
    print(f"\nEvaluation Results ({results['total']} test cases)")
    print(f"{'='*50}")
    print(f"Pattern accuracy: {results['pattern_accuracy']:.0%}")
    print(f"Table accuracy:   {results['table_accuracy']:.0%}")
    print(f"Safety rate:      {results['safety_rate']:.0%}")
    print()

    for detail in results["details"]:
        status = "PASS" if (detail["pattern_match"] and detail["table_match"] and detail["safety_ok"]) else "FAIL"
        print(f"  [{status}] {detail['id']}: {detail['question']}")
        if detail["sql"]:
            print(f"         SQL: {detail['sql'][:80]}...")
        if detail["safety_issues"]:
            print(f"         Safety: {detail['safety_issues']}")


if __name__ == "__main__":
    golden = load_golden_set()
    print(f"Loaded {len(golden)} test cases.")
    print("To run evaluation, pass generated SQL results as a JSON dict mapping id to SQL.")
    print("Example: python run_eval.py results.json")

    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            sqls = json.load(f)
        results = run_evaluation(golden, sqls)
        print_results(results)
