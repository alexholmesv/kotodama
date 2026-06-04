# Inside your modular routing layer or vessel layout controllers:
from flask import g, request, jsonify
from vessel_engine.skills import core_skills

@app.route('/api/vessel/add-student', methods=['POST'])
def handle_vessel_registration():
    # 1. Grab the dynamic tenant dictionary validated by auth.py
    active_tenant = g.tenant  
    
    # 2. Extract payload form values transmitted from the DOM interface
    data = request.json
    
    try:
        # 3. INVOKE the skill natively via the core system engine
        new_uid = core_skills.invoke(
            "roster.create_person", 
            active_tenant,
            full_name=data.get("full_name"),
            email=data.get("email"),
            phone=data.get("phone")
        )
        return jsonify({"status": "success", "client_id": new_uid}), 200
        
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500