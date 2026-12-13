from fastapi import APIRouter, Depends, HTTPException
from bson import ObjectId

from datetime import datetime, timezone
from typing import Literal

from app.database.conection import inventory_collection, inventory_request_collection, users_collection
from app.schemas.inventory import InventoryRequest

from app.database.conection import client
from app.utils.others import create_notification

from app.dependencies import get_current_user, get_current_admin

router = APIRouter(
    prefix="/inventory_request",
    tags=["Inventory Request"],
)

data_now = datetime.now(timezone.utc)

@router.post(
    "/"
)
async def create_request(
    request: InventoryRequest,
    user: dict = Depends(get_current_user)
    ):
    
    if user["role"] != "user":
        raise HTTPException(
            status_code=403,
            detail="Apenas usuários podem fazer essa socilicitação"
        )
    
    item = await inventory_collection.find_one(
        {"_id": ObjectId(request.item_id)}
    )

    if not item:
        raise HTTPException(
            status_code=404, 
            detail="Erro item não encontrado no inventário"
        )

    if request.quantity > item["quantity"]:
        raise HTTPException(
            status_code=400,
            detail="Erro, quantidade solicitada maior que a disponível"
        )

    if request.category != "insumo" and request.expected_return_date == None:
        raise HTTPException(
            status_code=400,
            detail="Erro precisa ser informado a data de retorno"
        )

    user_id = user["sub"]
    family_id = user["family_id"]

    if not user_id or not family_id:
        raise HTTPException(
            status_code=403,
            detail="Erro, não possui família vinculada"
        )

    #Criar solicitação
    request = {
        "item_id": ObjectId(request.item_id),
        "name": request.name,
        "category": request.category,
        "family_id": ObjectId(family_id),
        "requested_by": ObjectId(user_id),
        "quantity": request.quantity,
        "status": "pending",
        "created_at": data_now,
        "expected_return_date": (
            request.expected_return_date.isoformat()
            if request.expected_return_date
            else None
        ),
        "picked_up_at": None,
        "returned_at": None,
        "updated_at": data_now
    }

    try:
        result = await inventory_request_collection.insert_one(request)

        return {
            "message": "Solicitação enviada com sucesso"
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erro ao enviar a solicitação"
        )


#Buscar todas as solicitações pedentes = admin
@router.get(
    "/",
    dependencies=[Depends(get_current_admin)]
)
async def get_request():
    try:
        #Busca requisições no inventário
        result = await inventory_request_collection.find().to_list(length=None)

        if not result:
            raise HTTPException(
                status_code=404,
                detail="Não existe nenhuma solicitação"
            )

        response = []


        for request in result:    
            
            family_admin = await users_collection.find_one({"_id": request["requested_by"]})
              
            response.append({
                "id": str(request["_id"]),
                "item_id": str(request["item_id"]), 
                "item_name": request["name"],
                "quantity": request["quantity"],
                "category": request["category"],
                "status": request["status"],
                "created_at": request["created_at"].strftime("%d/%m/%Y"),
                "expected_return_date": (
                    datetime.fromisoformat(request["expected_return_date"]).strftime("%d/%m/%Y")
                    if request["expected_return_date"]
                    else None
                ),
                "updated_at": request["updated_at"].strftime("%d/%m/%Y"),
                "requested_by": str(request["requested_by"]),
                "family_id": str(request["family_id"]),
                "family_admin": {
                    "name": family_admin["name"],
                    "cpf": family_admin["cpf"]
                }
            })

        return response

    except Exception:
        raise

    except Exception as e:
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Erro ao buscar solicitações no inventário"
        )

#Pegar todas as solicitações do usuário
@router.get(
    "/mine"
)
async def get_request_user(
    user: dict = Depends(get_current_user),
    ):

        if user["role"] == "admin": 
            raise HTTPException(
                status_code=403,
                detail="Erro, somente usuários normais podem acessar essa rota"
            )

        user_id = user["sub"]

        try:

            result = await inventory_request_collection.find({
                "requested_by": ObjectId(user_id)
                }).to_list(length=None)

            if not result:
                raise HTTPException(
                    status_code=404,
                    detail="Não existe nenhuma solicitação"
                    )

            response = []


            for request in result:    
            
                family_admin = await users_collection.find_one({"_id": request["requested_by"]})

                response.append({
                    "id": str(request["_id"]),
                    "item_id": str(request["item_id"]), 
                    "item_name": request["name"],
                    "quantity": request["quantity"],
                    "category": request["category"],
                    "status": request["status"],
                    "created_at": request["created_at"].strftime("%d/%m/%Y"),
                    "expected_return_date": (
                        datetime.fromisoformat(request["expected_return_date"]).strftime("%d/%m/%Y")
                        if request["expected_return_date"]
                        else None
                    ),
                    "updated_at": request["updated_at"].strftime("%d/%m/%Y"),
                    "requested_by": str(request["requested_by"]),
                    "family_id": str(request["family_id"]),
                    "family_admin": {
                        "name": family_admin["name"],
                        "cpf": family_admin["cpf"]
                    }
                })

            return response
        
        except Exception:
            raise

        except Exception:
            raise HTTPException(
                status_code=500,
                detail="Erro ao buscar solicitações"
            )

#Rota de aprovar solicitação
@router.patch(
    "/{request_id}/approve",
    dependencies=[Depends(get_current_admin)]
)
async def approve_request(request_id: str):
    request = await inventory_request_collection.find_one({"_id": ObjectId(request_id)})
    
    if not request:
        raise HTTPException(
            status_code=404,
            detail="Erro essa solicitação não existe"
        )
        
    item = await inventory_collection.find_one({"_id": request["item_id"]})
    
    if not item:
        raise HTTPException(
            status_code=404,
            detail="Erro item não encontrado no inventário"
        )
        
    if item["quantity"] < request["quantity"]:
        raise HTTPException(
            status_code=400,
            detail="Erro, quantidade solicitada é maior que a disponível"
        )
    
    try:
        
        async with client.start_session() as session:
            async with await session.start_transaction():
                
                await inventory_request_collection.update_one(
                    {"_id": ObjectId(request_id)},
                    {
                        "$set": {
                            "status": "approved",
                            "updated_at": data_now
                        }
                    },
                    session=session
                )
                
                await inventory_collection.update_one(
                    {"_id": item["_id"]},
                    {
                        "$inc": {"quantity": -request["quantity"]}
                    },
                    session=session
                )
                
                await create_notification(
                    user_id=request["requested_by"],
                    request_id=request["_id"],
                    title="Solicitação aprovada",
                    message=f"Sua solicitação do item {request["name"]} foi aprovada. Aguardando retirada."
                )

                return {
                    "message": "Solicitação aprovada com sucesso"
                }
        
    except Exception as e:
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Erro ao aprovar solicitação"
        )

#Rota de rejeitar solicitação
@router.patch(
    "/{request_id}/reject",
    dependencies=[Depends(get_current_admin)]
)
async def reject_request(request_id: str):
    request = await inventory_request_collection.find_one({"_id": ObjectId(request_id)})

    if not request:
        raise HTTPException(
            status_code=404,
            detail="Erro essa solicitação não existe"
        )

    try:                
        await inventory_request_collection.update_one(
            {"_id": ObjectId(request_id)},
            {
                "$set": {
                    "status": "rejected"
                }
            }
        )
        
        await create_notification(
            user_id=request["requested_by"],
            request_id=request["_id"],
            title="Solicitação rejeitada",
            message=f"Sua solicitação do item {request["name"]} foi rejeitada."
        )
        
        return {
            "message": "Solicitação rejeitada com sucesso"
        }
        
    except Exception:
        raise HTTPException(    
            status_code=500,
            detail="Erro ao rejeitar solicitação"
        )


#Rota de retirada de item
@router.patch(
    "/{request_id}/pickup",
    dependencies=[Depends(get_current_admin)]
)
async def borrow_item(request_id: str):

    request = await inventory_request_collection.find_one({"_id": ObjectId(request_id)})

    if request["status"] != "approved":
        raise HTTPException(
            status_code=400,
            detail="Erro essa solicitação não está com status de aprovada"
        )

    try:

        if request["category"] == "insumo":
            result = await inventory_request_collection.update_one(
                {"_id": ObjectId(request_id)},
                {
                    "$set": {
                        "status": "completed",
                        "picked_up_at": data_now,
                        "updated_at": data_now
                    }
                }
            )

            if result.matched_count == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Erro essa solicitação não existe"
            )
        
        else:
            result = await inventory_request_collection.update_one(
                {"_id": ObjectId(request_id)},
                {
                    "$set": {
                        "status": "borrowed",
                        "picked_up_at": data_now,
                        "updated_at": data_now
                    }
                }
            )

            if result.matched_count == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Erro essa solicitação não existe"
            )


        return {
            "message": "Solicitação enviada com sucesso"
        }

    except Exception:
        raise

    except Exception as e:
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Erro ao enviar requisição"
        )

#Rota de retorno do item
@router.patch(
    "/{request_id}/return",
    dependencies=[Depends(get_current_admin)]
)
async def return_item(request_id: str):
    
    request = await inventory_request_collection.find_one({"_id": ObjectId(request_id)})

    if request["status"] != "borrowed":
        raise HTTPException(
            status_code=400,
            detail="Erro essa solicitação não está com status de aprovada"
        )

    item = await inventory_collection.find_one({"_id": request["item_id"]})
    
    if not item:
        raise HTTPException(
            status_code=404,
            detail="Erro item não encontrado no inventário"
        )

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                result = await inventory_request_collection.update_one(
                        {"_id": ObjectId(request_id)},
                        {
                            "$set": {
                                "status": "completed",
                                "returned_at": data_now,
                                "updated_at": data_now
                            }
                        },
                        session=session
                    )

                await inventory_collection.update_one(
                    {"_id": item["_id"]},
                    {
                        "$inc": {"quantity": +request["quantity"]}
                    },
                    session=session
                )

                if result.matched_count == 0:
                    raise HTTPException(
                        status_code=404,
                        detail="Erro essa solicitação não existe"
                )

                return {
                    "message": "Solicitação enviada com sucesso"
                }

    except Exception as e:
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Erro ao enviar requisição"
        )
        