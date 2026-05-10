#!/usr/bin/env python3
"""
Validation script to check if all components are properly implemented.
Run this before committing changes.
"""

import sys
from pathlib import Path

def check_imports():
    """Check if all modules can be imported."""
    print("=" * 70)
    print("Checking imports...")
    print("=" * 70)
    
    modules = [
        "data.workshop_config",
        "solver.scheduler",
        "des.simulation",
        "aas.model",
        "aps.scheduler",
        "aps.scenarios",
        "aps.replanner",
        "aps.objectives",
        "erp_adapter.client",
        "erp_adapter.mapper",
        "erp_adapter.mock_server",
        "mobile_api.main",
        "mobile_api.routes.operators",
        "mobile_api.routes.tasks",
        "mobile_api.routes.facts",
        "mobile_api.sync",
    ]
    
    failed = []
    for module_name in modules:
        try:
            __import__(module_name)
            print(f"✓ {module_name}")
        except Exception as e:
            print(f"✗ {module_name}: {e}")
            failed.append(module_name)
    
    if failed:
        print(f"\n❌ {len(failed)} modules failed to import")
        return False
    else:
        print(f"\n✅ All {len(modules)} modules imported successfully")
        return True


def check_config():
    """Check if workshop_config.py has all required attributes."""
    print("\n" + "=" * 70)
    print("Checking configuration...")
    print("=" * 70)
    
    from data import workshop_config
    
    required_attrs = [
        "PLANNING_START",
        "production_plan",
        "routes",
        "processing_times",
        "machine_types",
        "blank_types",
        "blank_inventory",
        "ppr_schedule",
        "skill_matrix",
        "operator_schedule",
        "defect_probability",
        "due_dates",
    ]
    
    missing = []
    for attr in required_attrs:
        if not hasattr(workshop_config, attr):
            print(f"✗ Missing: {attr}")
            missing.append(attr)
        else:
            print(f"✓ {attr}")
    
    if missing:
        print(f"\n❌ {len(missing)} required attributes missing")
        return False
    else:
        print(f"\n✅ All {len(required_attrs)} required attributes present")
        return True


def check_solver():
    """Check if solver can run."""
    print("\n" + "=" * 70)
    print("Checking solver...")
    print("=" * 70)
    
    try:
        from solver.scheduler import solve
        
        print("Running makespan solver...")
        result = solve(objective="makespan", time_limit_seconds=10)
        
        if isinstance(result, dict) and len(result) > 0:
            print(f"✓ Makespan solver returned {len(result)} operations")
            print(f"✅ Solver check passed")
            return True
        else:
            print("✗ Solver returned unexpected result")
            return False
            
    except Exception as e:
        print(f"✗ Solver check failed: {e}")
        return False


def check_des():
    """Check if DES simulation can run."""
    print("\n" + "=" * 70)
    print("Checking DES simulation...")
    print("=" * 70)
    
    try:
        from des.simulation import run_simulation
        
        print("Running FIFO simulation (first 5 operations)...")
        df = run_simulation(mode="fifo")
        
        if len(df) > 0:
            print(f"✓ FIFO simulation returned {len(df)} events")
            print(f"✅ DES check passed")
            return True
        else:
            print("✗ DES returned empty dataframe")
            return False
            
    except Exception as e:
        print(f"✗ DES check failed: {e}")
        return False


def check_aas():
    """Check if AAS can be built."""
    print("\n" + "=" * 70)
    print("Checking AAS...")
    print("=" * 70)
    
    try:
        from aas.model import build_aas
        
        print("Building AAS...")
        aas = build_aas()
        
        if aas is not None and hasattr(aas, '_submodels_dict'):
            submodels = list(aas._submodels_dict.keys())
            print(f"✓ AAS built with submodels: {', '.join(submodels)}")
            print(f"✅ AAS check passed")
            return True
        else:
            print("✗ AAS build failed")
            return False
            
    except Exception as e:
        print(f"✗ AAS check failed: {e}")
        return False


def check_aps():
    """Check if APS solver can run."""
    print("\n" + "=" * 70)
    print("Checking APS...")
    print("=" * 70)
    
    try:
        from aps.scheduler import solve_aps
        
        print("Running APS makespan solver...")
        result = solve_aps(objective="makespan", time_limit_seconds=10)
        
        if result["status"] in ("OPTIMAL", "FEASIBLE"):
            print(f"✓ APS solver: {result['status']}, makespan={result['makespan']}")
            print(f"✓ Scheduled {len(result['schedule'])} operations")
            print(f"✅ APS check passed")
            return True
        else:
            print(f"✗ APS solver failed: {result['status']}")
            return False
            
    except Exception as e:
        print(f"✗ APS check failed: {e}")
        return False


def check_mobile_api():
    """Check if mobile API can be created."""
    print("\n" + "=" * 70)
    print("Checking Mobile API...")
    print("=" * 70)
    
    try:
        from mobile_api.main import create_app
        
        print("Creating FastAPI app...")
        app = create_app()
        
        if app is not None:
            print(f"✓ FastAPI app created")
            print(f"✅ Mobile API check passed")
            return True
        else:
            print("✗ Failed to create FastAPI app")
            return False
            
    except Exception as e:
        print(f"✗ Mobile API check failed: {e}")
        return False


def main():
    """Run all validation checks."""
    print("\n" + "🔍" * 35)
    print("DES-Scheduling-Prototype Validation")
    print("🔍" * 35 + "\n")
    
    checks = [
        ("Imports", check_imports),
        ("Configuration", check_config),
        ("Solver", check_solver),
        ("DES", check_des),
        ("AAS", check_aas),
        ("APS", check_aps),
        ("Mobile API", check_mobile_api),
    ]
    
    results = {}
    for name, check_func in checks:
        try:
            results[name] = check_func()
        except KeyboardInterrupt:
            print("\n\n⚠️ Validation interrupted by user")
            sys.exit(1)
        except Exception as e:
            print(f"\n✗ {name} check crashed: {e}")
            results[name] = False
    
    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{name:<20} {status}")
    
    print("=" * 70)
    print(f"Result: {passed}/{total} checks passed")
    print("=" * 70)
    
    if passed == total:
        print("\n🎉 All validation checks passed!")
        return 0
    else:
        print(f"\n⚠️ {total - passed} checks failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
