from fastapi import APIRouter, HTTPException, Depends
from app.dependencies import get_current_admin
from datetime import date

from app.database.conection import families_collection, inventory_collection, inventory_request_collection, events_collection

router = APIRouter(
    prefix="/dashboard", 
    tags=["Dashboard"],
    dependencies=[Depends(get_current_admin)]
)

@router.get(
    "/"
)
async def get_dashboard():
    try:
        
        families = await families_collection.find().to_list(length=None)
        families_length = len(families)

        inventory = await inventory_collection.find().to_list(length=None)
        inventory_length = len(inventory)

        requests = await inventory_request_collection.find({"status": "pending"}).to_list(length=None)
        requests_length = len(requests)


        today = date.today().isoformat()

        events = await events_collection.find({
            "date": {"$gte": today}
        }).to_list(length=None)
        events_length = len(events)


        return {
            "families_len": families_length,
            "inventory_len": inventory_length,
            "requests_len": requests_length,
            "events_len": events_length
            }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erro ao solicitar dashboard"
        )
