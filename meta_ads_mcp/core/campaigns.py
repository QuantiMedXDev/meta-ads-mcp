"""Campaign-related functionality for Meta Ads API."""

import json
from typing import List, Optional, Dict, Any, Union
from .api import meta_api_tool, make_api_request, ensure_act_prefix
from .accounts import get_ad_accounts
from .server import mcp_server


@mcp_server.tool()
@meta_api_tool
async def get_campaigns(
    account_id: str, 
    access_token: Optional[str] = None, 
    limit: int = 10, 
    status_filter: str = "", 
    objective_filter: Union[str, List[str]] = "", 
    after: str = ""
) -> str:
    """
    Get campaigns for a Meta Ads account with optional filtering.
    
    Note: By default, the Meta API returns a subset of available fields. 
    Other fields like 'effective_status', 'spend_cap', 'budget_remaining',
    'promoted_object', 'source_campaign_id', etc., might be available but
    require specifying them in the API call (currently not exposed by this
    tool's parameters).
    
    Args:
        account_id: Meta Ads account ID (format: act_XXXXXXXXX)
        access_token: Meta API access token (optional - will use cached token if not provided)
        limit: Maximum number of campaigns to return (default: 10)
        status_filter: Filter by effective status (e.g., 'ACTIVE', 'PAUSED', 'ARCHIVED').
                       Maps to the 'effective_status' API parameter, which expects an array
                       (this function handles the required JSON formatting). Leave empty for all statuses.
        objective_filter: Filter by campaign objective(s). Can be a single objective string or a list of objectives.
                         Valid objectives: 'OUTCOME_AWARENESS', 'OUTCOME_TRAFFIC', 'OUTCOME_ENGAGEMENT',
                         'OUTCOME_LEADS', 'OUTCOME_SALES', 'OUTCOME_APP_PROMOTION'.
                         Examples: 'OUTCOME_LEADS' or ['OUTCOME_LEADS', 'OUTCOME_SALES'].
                         Leave empty for all objectives.
        after: Pagination cursor to get the next set of results
    """
    # Require explicit account_id
    if not account_id:
        return json.dumps({"error": "No account ID specified"}, indent=2)

    account_id = ensure_act_prefix(account_id)
    endpoint = f"{account_id}/campaigns"
    params = {
        "fields": "id,name,objective,status,daily_budget,lifetime_budget,buying_type,start_time,stop_time,created_time,updated_time,bid_strategy,special_ad_categories",
        "limit": limit
    }
    
    # Build filtering array for complex filtering
    filters = []
    
    if status_filter:
        # API expects an array, encode it as a JSON string
        params["effective_status"] = json.dumps([status_filter])
    
    # Handle objective filtering - supports both single string and list of objectives
    if objective_filter:
        # Convert single string to list for consistent handling
        objectives = [objective_filter] if isinstance(objective_filter, str) else objective_filter
        
        # Filter out empty strings
        objectives = [obj for obj in objectives if obj]
        
        if objectives:
            filters.append({
                "field": "objective",
                "operator": "IN",
                "value": objectives
            })
    
    # Add filtering parameter if we have filters
    if filters:
        params["filtering"] = json.dumps(filters)
    
    if after:
        params["after"] = after
    
    data = await make_api_request(endpoint, access_token, params)
    
    return json.dumps(data, indent=2)


@mcp_server.tool()
@meta_api_tool
async def get_campaign_details(campaign_id: str, access_token: Optional[str] = None) -> str:
    """
    Get detailed information about a specific campaign.

    Note: This function requests a specific set of fields ('id,name,objective,status,...'). 
    The Meta API offers many other fields for campaigns (e.g., 'effective_status', 'source_campaign_id', etc.) 
    that could be added to the 'fields' parameter in the code if needed.
    
    Args:
        campaign_id: Meta Ads campaign ID
        access_token: Meta API access token (optional - will use cached token if not provided)
    """
    if not campaign_id:
        return json.dumps({"error": "No campaign ID provided"}, indent=2)
    
    endpoint = f"{campaign_id}"
    params = {
        "fields": "id,name,objective,status,daily_budget,lifetime_budget,buying_type,start_time,stop_time,created_time,updated_time,bid_strategy,special_ad_categories,special_ad_category_country,budget_remaining,configured_status"
    }
    
    data = await make_api_request(endpoint, access_token, params)
    
    return json.dumps(data, indent=2)


@mcp_server.tool()
@meta_api_tool
async def create_campaign(
    account_id: str,
    name: str,
    objective: str,
    access_token: Optional[str] = None,
    status: str = "PAUSED",
    special_ad_categories: Optional[List[str]] = None,
    daily_budget: Optional[int] = None,
    lifetime_budget: Optional[int] = None,
    buying_type: Optional[str] = None,
    bid_strategy: str = "LOWEST_COST_WITHOUT_CAP",
    bid_cap: Optional[int] = None,
    spend_cap: Optional[int] = None,
    campaign_budget_optimization: Optional[bool] = None,
    ab_test_control_setups: Optional[List[Dict[str, Any]]] = None,
    use_adset_level_budgets: bool = False,
    is_adset_budget_sharing_enabled: bool = False
) -> str:
    """
    Create a Meta (Facebook/Instagram) ad campaign, the first step of campaign -> ad set -> ad.
    Choose CBO (campaign budget) or ABO (use_adset_level_budgets=True). Returns the campaign id.
    Campaigns have no start_time; schedule on the ad set.

    Args:
        account_id: Ad account ID (act_XXXXXXXXX)
        name: Campaign name
        objective: One of OUTCOME_AWARENESS, OUTCOME_TRAFFIC, OUTCOME_ENGAGEMENT, OUTCOME_LEADS,
            OUTCOME_SALES, OUTCOME_APP_PROMOTION. Legacy objectives (BRAND_AWARENESS, LINK_CLICKS,
            CONVERSIONS, APP_INSTALLS...) fail with 400.
        access_token: Optional; cached token used if omitted
        status: Initial status (default PAUSED)
        special_ad_categories: List of special ad categories, if any
        daily_budget / lifetime_budget: In cents; ignored when use_adset_level_budgets=True
        buying_type: e.g. AUCTION
        bid_strategy: LOWEST_COST_WITHOUT_CAP (default), LOWEST_COST_WITH_BID_CAP, COST_CAP,
            LOWEST_COST_WITH_MIN_ROAS. BID_CAP/COST_CAP make bid_amount required on every child ad set.
        bid_cap: In cents
        spend_cap: Campaign spend limit in cents
        campaign_budget_optimization: Enable CBO (ignored when use_adset_level_budgets=True)
        ab_test_control_setups: e.g. [{"name": "Creative A", "ad_format": "SINGLE_IMAGE"}]
        use_adset_level_budgets: True = budgets on ad sets (ABO) (default False)
        is_adset_budget_sharing_enabled: Budget sharing across ad sets (default False; standard campaigns use False)
    """
    # Check required parameters
    if not account_id:
        return json.dumps({"error": "No account ID provided"}, indent=2)
    
    if not name:
        return json.dumps({"error": "No campaign name provided"}, indent=2)
        
    if not objective:
        return json.dumps({"error": "No campaign objective provided"}, indent=2)

    account_id = ensure_act_prefix(account_id)

    # Track whether the user explicitly provided special_ad_categories
    _user_provided_categories = special_ad_categories is not None
    
    # Special_ad_categories is required by the API, set default if not provided
    if special_ad_categories is None:
        special_ad_categories = []
    
    # Only warn if user omitted special_ad_categories entirely.
    # If they explicitly passed [] they are saying none are needed.
    compliance_warning = None
    if objective == "OUTCOME_LEADS" and not special_ad_categories and not _user_provided_categories:
        compliance_warning = (
            "Warning: Campaign objective is OUTCOME_LEADS but no special_ad_categories were specified. "
            "If this campaign is for a regulated industry (insurance, housing, employment, credit), "
            "you must set special_ad_categories (e.g., FINANCIAL_PRODUCTS_SERVICES, HOUSING, EMPLOYMENT, CREDIT) "
            "to comply with Meta advertising policies. Ads without the correct category may be rejected."
        )
    
    # For this example, we'll add a fixed daily budget if none is provided and we're not using ad set level budgets
    if not daily_budget and not lifetime_budget and not use_adset_level_budgets:
        daily_budget = "1000"  # Default to $10 USD
    
    endpoint = f"{account_id}/campaigns"
    
    params = {
        "name": name,
        "objective": objective,
        "status": status,
        "special_ad_categories": json.dumps(special_ad_categories),  # Properly format as JSON string
        "is_adset_budget_sharing_enabled": "true" if is_adset_budget_sharing_enabled else "false"  # Required by Meta API
    }
    
    # Only set campaign-level budgets if we're not using ad set level budgets
    if not use_adset_level_budgets:
        # Convert budget values to strings if they aren't already
        if daily_budget is not None:
            params["daily_budget"] = str(daily_budget)

        if lifetime_budget is not None:
            params["lifetime_budget"] = str(lifetime_budget)

        if campaign_budget_optimization is not None:
            params["campaign_budget_optimization"] = "true" if campaign_budget_optimization else "false"
    else:
        # Meta API v24 requires is_adset_budget_sharing_enabled when not using campaign budget
        params["is_adset_budget_sharing_enabled"] = "false"

    # Add new parameters
    if buying_type:
        params["buying_type"] = buying_type
    
    if bid_strategy and not use_adset_level_budgets:
        params["bid_strategy"] = bid_strategy
    
    if bid_cap is not None:
        params["bid_cap"] = str(bid_cap)
    
    if spend_cap is not None:
        params["spend_cap"] = str(spend_cap)
    
    if ab_test_control_setups:
        params["ab_test_control_setups"] = json.dumps(ab_test_control_setups)
    
    try:
        data = await make_api_request(endpoint, access_token, params, method="POST")
        
        # Add a note about budget strategy if using ad set level budgets
        if use_adset_level_budgets:
            data["budget_strategy"] = "ad_set_level"
            data["note"] = "Campaign created with ad set level budgets. Set budgets when creating ad sets within this campaign."
        
        if compliance_warning:
            data["compliance_warning"] = compliance_warning
        
        return json.dumps(data, indent=2)
    except Exception as e:
        error_msg = str(e)
        return json.dumps({
            "error": "Failed to create campaign",
            "details": error_msg,
            "params_sent": params
        }, indent=2)


@mcp_server.tool()
@meta_api_tool
async def update_campaign(
    campaign_id: str,
    access_token: Optional[str] = None,
    name: Optional[str] = None,
    status: Optional[str] = None,
    special_ad_categories: Optional[List[str]] = None,
    daily_budget: Optional[int] = None,
    lifetime_budget: Optional[int] = None,
    bid_strategy: Optional[str] = None,
    bid_cap: Optional[int] = None,
    spend_cap: Optional[int] = None,
    campaign_budget_optimization: Optional[bool] = None,
    objective: Optional[str] = None,  # Add objective if it's updatable
    use_adset_level_budgets: Optional[bool] = None,  # Add other updatable fields as needed based on API docs
    adset_budgets: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    Update an existing campaign. Campaigns have no start_time; schedule on the ad set.

    To migrate CBO -> ABO, pass adset_budgets (one entry per ad set); Meta moves the budget to the
    ad sets atomically. use_adset_level_budgets does NOT persist this migration.

    Args:
        campaign_id: Campaign ID
        access_token: Optional; cached token used if omitted
        name: New name
        status: e.g. ACTIVE, PAUSED
        special_ad_categories: List of special ad categories
        daily_budget / lifetime_budget: In cents
        bid_strategy: New bid strategy
        bid_cap: In cents
        spend_cap: Campaign spend limit in cents
        campaign_budget_optimization: Enable/disable CBO
        objective: New objective (may not be updatable)
        use_adset_level_budgets: Deprecated; use adset_budgets
        adset_budgets: [{"adset_id": "1234", "daily_budget": 5000}, ...] (cents)
    """
    if not campaign_id:
        return json.dumps({"error": "No campaign ID provided"}, indent=2)

    endpoint = f"{campaign_id}"
    
    params = {}
    
    # Add parameters to the request only if they are provided
    if name is not None:
        params["name"] = name
    if status is not None:
        params["status"] = status
    if special_ad_categories is not None:
        # Note: Updating special_ad_categories might have specific API rules or might not be allowed after creation.
        # The API might require an empty list `[]` to clear categories. Check Meta Docs.
        params["special_ad_categories"] = json.dumps(special_ad_categories)
    
    # Handle budget parameters based on use_adset_level_budgets setting
    if use_adset_level_budgets is not None:
        if use_adset_level_budgets:
            # Remove campaign-level budgets when switching to ad set level budgets
            params["daily_budget"] = ""
            params["lifetime_budget"] = ""
            if campaign_budget_optimization is not None:
                params["campaign_budget_optimization"] = "false"
        else:
            # If switching back to campaign-level budgets, use the provided budget values
            if daily_budget is not None:
                if daily_budget == "":
                    params["daily_budget"] = ""
                else:
                    params["daily_budget"] = str(daily_budget)
            if lifetime_budget is not None:
                if lifetime_budget == "":
                    params["lifetime_budget"] = ""
                else:
                    params["lifetime_budget"] = str(lifetime_budget)
            if campaign_budget_optimization is not None:
                params["campaign_budget_optimization"] = "true" if campaign_budget_optimization else "false"
    else:
        # Normal budget updates when not changing budget strategy
        if daily_budget is not None:
            # To remove budget, set to empty string
            if daily_budget == "":
                params["daily_budget"] = ""
            else:
                params["daily_budget"] = str(daily_budget)
        if lifetime_budget is not None:
            # To remove budget, set to empty string
            if lifetime_budget == "":
                params["lifetime_budget"] = ""
            else:
                params["lifetime_budget"] = str(lifetime_budget)
        if campaign_budget_optimization is not None:
            params["campaign_budget_optimization"] = "true" if campaign_budget_optimization else "false"
    
    if bid_strategy is not None:
        params["bid_strategy"] = bid_strategy
    if bid_cap is not None:
        params["bid_cap"] = str(bid_cap)
    if spend_cap is not None:
        params["spend_cap"] = str(spend_cap)
    if objective is not None:
        params["objective"] = objective # Caution: Objective changes might reset learning or be restricted

    # adset_budgets migrates CBO → ABO atomically: Meta removes the campaign-level
    # budget and assigns the per-ad-set daily budgets in one call.
    # make_api_request JSON-encodes lists for POST form data.
    if adset_budgets is not None:
        params["adset_budgets"] = adset_budgets

    if not params:
        return json.dumps({"error": "No update parameters provided"}, indent=2)

    try:
        # Use POST method for updates as per Meta API documentation
        data = await make_api_request(endpoint, access_token, params, method="POST")
        
        # Add a note about budget strategy if switching to ad set level budgets
        if adset_budgets is not None:
            data["budget_strategy"] = "ad_set_level"
            data["note"] = (
                "Campaign migrated to ad set level budgets via adset_budgets. "
                "The campaign-level Advantage budget has been removed and the provided "
                "daily budgets have been assigned to each ad set."
            )
        elif use_adset_level_budgets is not None and use_adset_level_budgets:
            data["budget_strategy"] = "ad_set_level"
            data["note"] = (
                "use_adset_level_budgets=true sent empty daily_budget/lifetime_budget "
                "values; Meta typically ignores these. To reliably migrate CBO → ABO, "
                "call update_campaign with adset_budgets=[{adset_id, daily_budget}, ...]."
            )

        return json.dumps(data, indent=2)
    except Exception as e:
        error_msg = str(e)
        # Include campaign_id in error for better context
        return json.dumps({
            "error": f"Failed to update campaign {campaign_id}",
            "details": error_msg,
            "params_sent": params # Be careful about logging sensitive data if any
        }, indent=2) 