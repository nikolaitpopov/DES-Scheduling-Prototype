#!/usr/bin/env python3
"""
System Validation Script

Runs a quick smoke test of all major components to ensure the system is working.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

def test_imports():
    """Test that all modules can be imported."""
    print("=" * 70)
    print("STEP 1: Testing module imports...")
    print("=" * 70)
    
    try:
        from data.workshop_config import production_plan, routes
        print("✓ data.workshop_config")
        
        from solver.scheduler import solve
        print("✓ solver.scheduler")
        
        from des.simulation import run_simulation
        print("✓ des.simulation")
        
        from aas.model import build_aas
        print("✓ aas.model")
        
        from aps.scheduler import solve_aps
        print("✓ aps.scheduler")
        
        from aps.scenarios import run_scenarios, PlanningScenario, ObjectiveStrategy
        print("✓ aps.scenarios")
        
        from aps.replanner import detect_deviations, ProductionFact
        print("✓ aps.replanner")
        
        from erp_adapter.client import fetch_production_orders
        print("✓ erp_adapter.client")
        
        from erp_adapter.mapper import map_to_production_plan
        print("✓ erp_adapter.mapper")
        
        from mobile_api.main import app
        print("✓ mobile_api.main")
        
        print("\n✅ All imports successful!\n")
        return True
    except Exception as e:
        print(f"\n❌ Import failed: {e}\n")
        return False


def test_solver():
    """Test basic solver functionality."""
    print("=" * 70)
    print("STEP 2: Testing solver...")
    print("=" * 70)
    
    try:
        from solver.scheduler import solve
        
        print("Solving with makespan objective...")
        schedule = solve(objective="makespan", time_limit_seconds=30)
        print(f"✓ Schedule contains {len(schedule)} operations")
        print(f"✓ Sample: {list(schedule.items())[0]}")
        
        print("\n✅ Solver working!\n")
        return True
    except Exception as e:
        print(f"\n❌ Solver failed: {e}\n")
        return False


def test_aps():
    """Test APS solver with operator assignment."""
    print("=" * 70)
    print("STEP 3: Testing APS...")
    print("=" * 70)
    
    try:
        from aps.scheduler import solve_aps
        
        print("Solving with operator assignment...")
        result = solve_aps(objective="makespan", time_limit_seconds=30)
        print(f"✓ Status: {result['status']}")
        print(f"✓ Makespan: {result['makespan']} minutes")
        print(f"✓ Schedule contains {len(result['schedule'])} operations")
        
        # Check operator assignment
        sample_key = list(result['schedule'].keys())[0]
        sample_val = result['schedule'][sample_key]
        print(f"✓ Sample with operator: {sample_key} → {sample_val}")
        
        print("\n✅ APS working!\n")
        return True
    except Exception as e:
        print(f"\n❌ APS failed: {e}\n")
        return False


def test_aas():
    """Test AAS model building and persistence."""
    print("=" * 70)
    print("STEP 4: Testing AAS...")
    print("=" * 70)
    
    try:
        from aas.model import build_aas, write_schedule_to_aas, read_schedule_from_aas
        from solver.scheduler import solve
        
        print("Building AAS...")
        aas = build_aas()
        print(f"✓ AAS built with {len(aas._submodels_dict)} submodels")
        
        print("Testing schedule roundtrip...")
        schedule = solve(objective="makespan", time_limit_seconds=10)
        write_schedule_to_aas(aas, schedule)
        recovered = read_schedule_from_aas(aas)
        print(f"✓ Wrote {len(schedule)} operations")
        print(f"✓ Read back {len(recovered)} operations")
        assert len(schedule) == len(recovered)
        
        print("\n✅ AAS working!\n")
        return True
    except Exception as e:
        print(f"\n❌ AAS failed: {e}\n")
        return False


def test_des():
    """Test DES simulation."""
    print("=" * 70)
    print("STEP 5: Testing DES (limited run for speed)...")
    print("=" * 70)
    
    try:
        from des.simulation import run_simulation
        from solver.scheduler import solve
        
        # Reduce problem size temporarily for faster test
        from data import workshop_config
        original_plan = workshop_config.production_plan.copy()
        workshop_config.production_plan = {"A": 1, "B": 1}  # Small test
        
        try:
            print("Running FIFO simulation...")
            df_fifo = run_simulation(mode="fifo")
            print(f"✓ FIFO completed: {len(df_fifo)} events")
            
            print("Running scheduled simulation...")
            schedule = solve(objective="makespan", time_limit_seconds=10)
            df_scheduled = run_simulation(mode="scheduled", schedule=schedule)
            print(f"✓ Scheduled completed: {len(df_scheduled)} events")
            
            print("\n✅ DES working!\n")
            return True
        finally:
            # Restore original config
            workshop_config.production_plan = original_plan
            
    except Exception as e:
        print(f"\n❌ DES failed: {e}\n")
        return False


def test_erp_adapter():
    """Test ERP adapter mapping."""
    print("=" * 70)
    print("STEP 6: Testing ERP adapter...")
    print("=" * 70)
    
    try:
        from erp_adapter.mapper import map_to_production_plan
        
        raw_orders = [
            {
                "order_id": "ПЗ-001",
                "product_type": "A",
                "quantity": 2,
                "due_date_iso": "2025-01-06T17:00:00",
                "priority": 1,
                "route_code": "МАРШРУТ-А",
            }
        ]
        
        result = map_to_production_plan(raw_orders)
        print(f"✓ Mapped {len(result['production_plan'])} products")
        print(f"✓ Production plan: {result['production_plan']}")
        print(f"✓ Due dates: {result['due_dates']}")
        
        print("\n✅ ERP adapter working!\n")
        return True
    except Exception as e:
        print(f"\n❌ ERP adapter failed: {e}\n")
        return False


def test_mobile_api():
    """Test mobile API endpoints."""
    print("=" * 70)
    print("STEP 7: Testing Mobile API...")
    print("=" * 70)
    
    try:
        from fastapi.testclient import TestClient
        from mobile_api.main import app
        
        client = TestClient(app)
        
        print("Testing GET /operators...")
        response = client.get("/operators")
        assert response.status_code == 200
        operators = response.json()
        print(f"✓ Found {len(operators)} operators")
        
        print("Testing GET /tasks...")
        response = client.get("/tasks?operator_id=Иванов И.И.")
        assert response.status_code == 200
        tasks = response.json()
        print(f"✓ Found {len(tasks)} tasks")
        
        print("Testing POST /facts...")
        response = client.post("/facts", json={
            "job_id": "A_1",
            "operation": "op1",
            "actual_start": 0,
            "actual_end": 3,
            "status": "done",
        })
        assert response.status_code == 200
        result = response.json()
        print(f"✓ Fact accepted: {result['status']}")
        
        print("\n✅ Mobile API working!\n")
        return True
    except Exception as e:
        print(f"\n❌ Mobile API failed: {e}\n")
        return False


def main():
    """Run all validation tests."""
    print("\n" + "=" * 70)
    print("DES SCHEDULING PROTOTYPE - SYSTEM VALIDATION")
    print("=" * 70 + "\n")
    
    results = {
        "Imports": test_imports(),
        "Solver": test_solver(),
        "APS": test_aps(),
        "AAS": test_aas(),
        "DES": test_des(),
        "ERP Adapter": test_erp_adapter(),
        "Mobile API": test_mobile_api(),
    }
    
    print("=" * 70)
    print("VALIDATION SUMMARY")
    print("=" * 70)
    
    all_passed = True
    for component, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{component:<20} {status}")
        if not passed:
            all_passed = False
    
    print("=" * 70)
    
    if all_passed:
        print("\n🎉 All components validated successfully!")
        print("System is ready for use.\n")
        return 0
    else:
        print("\n⚠️  Some components failed validation.")
        print("Please check the error messages above.\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
