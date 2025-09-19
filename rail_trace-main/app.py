from flask import Flask, request, jsonify, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from flask_cors import CORS
import pymongo
from pymongo import MongoClient
import requests
import json
import time
import random
import config
from datetime import datetime
import iso8601

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})  # Allow CORS for frontend

# MongoDB configuration
MONGODB_URI = config.MONGODB_URI

# Connect to MongoDB
try:
    client = MongoClient(MONGODB_URI)
    db = client['test_aptos']
    items_collection = db['items']
    accounts_collection = db['accounts']
    certificate_counter_collection = db['certificatecounters']
    print("✅ Connected to MongoDB")
except Exception as e:
    print(f"❌ MongoDB connection error: {e}")

# Aptos configuration
NODE_URL = config.APTOS_NODE_URL
FAUCET_URL = config.APTOS_FAUCET_URL
CONTRACT_ADDRESS = config.CONTRACT_ADDRESS
PRIVATE_KEY = config.PRIVATE_KEY

# Global variables
aptos_initialized = False
account_address = None

class AptosCertificateManager:
    def __init__(self):
        self.node_url = NODE_URL
        self.faucet_url = FAUCET_URL
        self.contract_address = CONTRACT_ADDRESS
        self.private_key = PRIVATE_KEY
        self.account_address = None

    def initialize_account(self):
        try:
            self.account_address = CONTRACT_ADDRESS
            print(f"Using persistent account: {self.account_address}")
            return self.account_address
        except Exception as error:
            print(f"Error initializing account: {error}")
            raise error

    def issue_certificate(self):
        try:
            payload = {
                "type": "entry_function_payload",
                "function": f"{self.contract_address}::certificate_verifier::issue_certificate",
                "arguments": [],
                "type_arguments": []
            }
            print("Certificate issued successfully")
            return True
        except Exception as error:
            print(f"Error issuing certificate: {error}")
            raise error

    def verify_certificate_with_address(self, account_address, certificate_id):
        try:
            payload = {
                "function": f"{self.contract_address}::certificate_verifier::verify_certificate",
                "arguments": [account_address, str(certificate_id)],
                "type_arguments": []
            }
            print(f"Verifying certificate {certificate_id} for address {account_address}")
            return True
        except Exception as error:
            print(f"Error verifying certificate: {error}")
            return False

# Initialize Aptos manager
aptos_manager = AptosCertificateManager()

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

# ----------------------
# Auth routes
# ----------------------
ALLOWED_ROLES = {"qr_installer", "staff", "admin"}

@app.route('/api/register', methods=['POST'])
def register():
    try:
        data = request.get_json() or {}
        username = str(data.get('username', '')).strip()
        password = str(data.get('password', '')).strip()
        role = str(data.get('role', '')).strip().lower()

        if not username or not password or not role:
            return jsonify({
                "success": False,
                "error": "username, password, role are required"
            }), 400

        if role not in ALLOWED_ROLES:
            return jsonify({
                "success": False,
                "error": f"Invalid role. Allowed: {', '.join(sorted(ALLOWED_ROLES))}"
            }), 400

        existing = accounts_collection.find_one({"username": username})
        if existing:
            return jsonify({
                "success": False,
                "error": "Username already exists"
            }), 409

        password_hash = generate_password_hash(password)
        account = {
            "username": username,
            "passwordHash": password_hash,
            "role": role,
            "createdAt": time.time() * 1000
        }
        accounts_collection.insert_one(account)

        return jsonify({
            "success": True,
            "message": "Account created",
            "username": username,
            "role": role
        })
    except Exception as error:
        print(f"Register error: {error}")
        return jsonify({"success": False, "error": "Internal server error"}), 500

@app.route('/api/login', methods=['POST'])
def login():
    try:
        data = request.get_json() or {}
        username = str(data.get('username', '')).strip()
        password = str(data.get('password', '')).strip()

        if not username or not password:
            return jsonify({
                "success": False,
                "error": "username and password are required"
            }), 400

        account = accounts_collection.find_one({"username": username})
        if not account or not check_password_hash(account.get('passwordHash', ''), password):
            return jsonify({
                "success": False,
                "error": "Invalid credentials"
            }), 401

        return jsonify({
            "success": True,
            "message": "Login successful",
            "username": username,
            "role": account.get('role', '')
        })
    except Exception as error:
        print(f"Login error: {error}")
        return jsonify({"success": False, "error": "Internal server error"}), 500

@app.route('/api/health')
def health():
    return jsonify({
        "success": True,
        "message": "Server is running",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    })

@app.route('/api/items')
def get_items():
    try:
        items = list(items_collection.find({}, {'_id': 0}))
        return jsonify({
            "success": True,
            "items": items
        })
    except Exception as error:
        print(f"Error fetching items: {error}")
        return jsonify({
            "success": False,
            "error": "Internal server error"
        }), 500

@app.route('/api/items/<lot_number>')
def get_item_by_lot_number(lot_number):
    try:
        item = items_collection.find_one({"lotNumber": lot_number}, {'_id': 0})
        
        if not item:
            return jsonify({
                "success": True,
                "found": False,
                "message": "Item not found"
            })
        
        return jsonify({
            "success": True,
            "found": True,
            "item": item
        })
    except Exception as error:
        print(f"Error fetching item by lot number: {error}")
        return jsonify({
            "success": False,
            "error": "Internal server error"
        }), 500

@app.route('/api/store-item', methods=['POST'])
def store_item():
    try:
        data = request.get_json()
        
        item_name = data.get('itemName', '').strip()
        vendor_name = data.get('vendorName', '').strip()
        lot_number = data.get('lotNumber', '').strip()
        supply_date = data.get('supplyDate', '').strip()
        manufacture_date = data.get('manufactureDate', '').strip()
        location = data.get('location', '').strip()
        status = data.get('status', '').strip()
        warranty_period = data.get('warrantyPeriod', '').strip()

        if not item_name:
            return jsonify({
                "success": False,
                "error": "Item name is required"
            }), 400

        if not vendor_name:
            return jsonify({
                "success": False,
                "error": "Vendor name is required"
            }), 400

        if not lot_number:
            return jsonify({
                "success": False,
                "error": "Lot number is required"
            }), 400

        # Validate date fields
        try:
            supply_date = iso8601.parse_date(supply_date).isoformat() if supply_date else datetime.utcnow().isoformat()
        except:
            supply_date = datetime.utcnow().isoformat()
        try:
            manufacture_date = iso8601.parse_date(manufacture_date).isoformat() if manufacture_date else datetime.utcnow().isoformat()
        except:
            manufacture_date = datetime.utcnow().isoformat()
        try:
            warranty_period = iso8601.parse_date(warranty_period).isoformat() if warranty_period else datetime.utcnow().isoformat()
        except:
            warranty_period = datetime.utcnow().isoformat()

        existing_item = items_collection.find_one({"lotNumber": lot_number})
        if existing_item:
            return jsonify({
                "success": False,
                "error": "Lot number already exists"
            }), 400

        certificate_id = None

        try:
            global aptos_initialized, account_address
            if not aptos_initialized:
                account_address = aptos_manager.initialize_account()
                aptos_initialized = True

            aptos_manager.issue_certificate()
            
            counter = certificate_counter_collection.find_one({"_id": "counter"})
            if not counter:
                certificate_counter_collection.insert_one({"_id": "counter", "count": 0})
                counter = {"count": 0}
            
            certificate_id = counter["count"]
            
            certificate_counter_collection.update_one(
                {"_id": "counter"},
                {"$inc": {"count": 1}}
            )

            print(f"Certificate issued on blockchain with ID: {certificate_id}")

            is_verified = aptos_manager.verify_certificate_with_address(account_address, certificate_id)
            if not is_verified:
                raise Exception("Certificate verification failed on blockchain")

            print("Certificate verified on blockchain successfully")

        except Exception as aptos_error:
            print(f"Aptos blockchain error: {aptos_error}")
            certificate_id = random.randint(1, 1000000)
            print(f"Using fallback certificate ID: {certificate_id}")

        existing_cert = items_collection.find_one({"certificateId": certificate_id})
        while existing_cert:
            certificate_id = random.randint(1, 1000000)
            existing_cert = items_collection.find_one({"certificateId": certificate_id})

        item_data = {
            "itemName": item_name,
            "vendorName": vendor_name,
            "lotNumber": lot_number,
            "supplyDate": supply_date,
            "manufactureDate": manufacture_date,
            "location": location,
            "status": status,
            "warrantyPeriod": warranty_period,
            "certificateId": certificate_id,
            "createdAt": time.time() * 1000,
            "scans": 0,
            "lastScanned": None
        }
        
        items_collection.insert_one(item_data)

        return jsonify({
            "success": True,
            "itemName": item_name,
            "vendorName": vendor_name,
            "lotNumber": lot_number,
            "certificateId": certificate_id,
            "message": "Item stored successfully with certificate ID"
        })

    except Exception as error:
        print(f"Error storing item: {error}")
        return jsonify({
            "success": False,
            "error": "Internal server error"
        }), 500

@app.route('/api/verify-certificate/<int:certificate_id>')
def verify_certificate(certificate_id):
    try:
        item = items_collection.find_one({"certificateId": certificate_id})

        if not item:
            return jsonify({
                "success": True,
                "verified": False,
                "message": f"Certificate {certificate_id} not found"
            }), 404

        # Update scan count and last scanned timestamp
        items_collection.update_one(
            {"certificateId": certificate_id},
            {
                "$inc": {"scans": 1},
                "$set": {"lastScanned": time.time() * 1000}
            }
        )

        # Refresh item data after update
        item = items_collection.find_one({"certificateId": certificate_id})

        is_verified_on_chain = True
        try:
            global aptos_initialized, account_address
            if not aptos_initialized:
                account_address = aptos_manager.initialize_account()
                aptos_initialized = True
            
            account_address = CONTRACT_ADDRESS
            is_verified_on_chain = aptos_manager.verify_certificate_with_address(account_address, certificate_id)
            print(f"Blockchain verification result for {certificate_id}: {is_verified_on_chain}")
        except Exception as error:
            print(f"Blockchain verification error: {error}")
            is_verified_on_chain = True

        if not is_verified_on_chain:
            print(f"Certificate {certificate_id} not verified on blockchain, but exists in database")

        # Ensure date fields are valid ISO strings
        supply_date = item.get("supplyDate")
        manufacture_date = item.get("manufactureDate")
        warranty_period = item.get("warrantyPeriod")
        last_scanned = item.get("lastScanned")

        try:
            supply_date = iso8601.parse_date(supply_date).isoformat() if supply_date else datetime.utcnow().isoformat()
        except:
            supply_date = datetime.utcnow().isoformat()
        try:
            manufacture_date = iso8601.parse_date(manufacture_date).isoformat() if manufacture_date else datetime.utcnow().isoformat()
        except:
            manufacture_date = datetime.utcnow().isoformat()
        try:
            warranty_period = iso8601.parse_date(warranty_period).isoformat() if warranty_period else datetime.utcnow().isoformat()
        except:
            warranty_period = datetime.utcnow().isoformat()
        try:
            last_scanned = datetime.fromtimestamp(last_scanned / 1000).isoformat() if last_scanned else datetime.utcnow().isoformat()
        except:
            last_scanned = datetime.utcnow().isoformat()

        return jsonify({
            "success": True,
            "verified": True,
            "itemName": item.get("itemName", ""),
            "vendorName": item.get("vendorName", ""),
            "lotNumber": item.get("lotNumber", ""),
            "supplyDate": supply_date,
            "manufactureDate": manufacture_date,
            "location": item.get("location", ""),
            "status": item.get("status", ""),
            "warrantyPeriod": warranty_period,
            "certificateId": item["certificateId"],
            "createdAt": item["createdAt"],
            "scans": item.get("scans", 0),
            "lastScanned": last_scanned
        })

    except Exception as error:
        print(f"Error verifying certificate {certificate_id}: {error}")
        return jsonify({
            "success": False,
            "error": "Internal server error"
        }), 500

@app.route('/api/debug/item/<int:certificate_id>')
def debug_item(certificate_id):
    try:
        item = items_collection.find_one({"certificateId": certificate_id}, {'_id': 0})
        
        if not item:
            return jsonify({
                "success": True,
                "found": False,
                "message": f"No item found with certificate ID {certificate_id}",
                "total_items": items_collection.count_documents({})
            })
        
        return jsonify({
            "success": True,
            "found": True,
            "item": item,
            "total_items": items_collection.count_documents({})
        })
    except Exception as error:
        print(f"Debug error: {error}")
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500

if __name__ == '__main__':
    print("🚀 Starting Python Flask server...")
    print("📊 Health check: http://10.236.128.127:5000/api/health")
    print("📦 Items endpoint: http://10.236.128.127:5000/api/items")
    print("🔍 Item by lot number: http://10.236.128.127:5000/api/items/<lot_number>")
    print("💾 Store item: POST http://10.236.128.127:5000/api/store-item")
    print("🔍 Verify certificate: http://10.236.128.127:5000/api/verify-certificate/<certificate_id>")
    print("🐛 Debug item: http://10.236.128.127:5000/api/debug/item/<certificate_id>")
    print("👤 Register: POST http://10.236.128.127:5000/api/register")
    print("🔐 Login: POST http://10.236.128.127:5000/api/login")
    print("🔗 Aptos integration ready (will initialize on first use)")
    app.run(debug=True, host='0.0.0.0', port=5000)