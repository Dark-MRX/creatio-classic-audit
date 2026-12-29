define("UsrOrderPageV2", ["ServiceHelper", "ProcessModuleUtilities", "ConfigurationConstants"],
    function(ServiceHelper, ProcessModuleUtilities, ConfigurationConstants) {
    return {
        entitySchemaName: "Order",
        attributes: {
            "UsrDiscountApproved": {
                dataValueType: Terrasoft.DataValueType.BOOLEAN,
                type: Terrasoft.ViewModelColumnType.VIRTUAL_COLUMN,
                value: false
            },
            "UsrUrgentFlag": {
                dataValueType: Terrasoft.DataValueType.BOOLEAN,
                dependencies: [
                    {
                        columns: ["Amount"],
                        methodName: "onAmountChanged"
                    }
                ]
            }
        },
        details: /**SCHEMA_DETAILS*/{
            "UsrOrderLinesDetail": {
                schemaName: "UsrOrderLinesDetailV2",
                filter: {
                    detailColumn: "UsrOrder",
                    masterColumn: "Id"
                }
            }
        }/**SCHEMA_DETAILS*/,
        businessRules: /**SCHEMA_BUSINESS_RULES*/{
            "UsrApprovalReason": {
                "VisibleByDiscount": {
                    ruleType: 0,
                    property: 0,
                    logical: 0
                }
            }
        }/**SCHEMA_BUSINESS_RULES*/,
        methods: {
            onAmountChanged: function() {
                var amount = this.get("Amount");
                if (amount > 50000) {
                    this.set("UsrUrgentFlag", true);
                }
            },
            onSendToErpClick: function() {
                var orderId = this.get("Id");
                ServiceHelper.callService("UsrErpSyncService", "PushOrder", function(resp) {
                    if (resp && resp.Success) {
                        this.showInformationDialog("Order synced successfully.");
                        this.sandbox.publish("ReloadOrderStatus", null, [this.sandbox.id]);
                    }
                }, { orderId: orderId }, this);
            },
            asyncValidate: function(callback, scope) {
                var esq = Ext.create("Terrasoft.EntitySchemaQuery", {
                    rootSchemaName: "UsrApprovalLog"
                });
                esq.addColumn("Id");
                var self = this;
                esq.getEntityCollection(function(result) {
                    var amount = self.get("Amount");
                    if (amount > 100000 && result.collection.getCount() === 0) {
                        callback.call(scope, { success: false, message: "Approval required." });
                        return;
                    }
                    callback.call(scope, { success: true });
                }, this);
            },
            onRunApprovalProcess: function() {
                ProcessModuleUtilities.executeProcess({
                    sysProcessName: "UsrOrderApprovalProcess",
                    parameters: { RecordId: this.get("Id") }
                });
            }
        },
        diff: /**SCHEMA_DIFF*/[
            {
                "operation": "insert",
                "name": "UsrApprovalReason",
                "parentName": "Header",
                "propertyName": "items",
                "values": {
                    "bindTo": "UsrApprovalReason",
                    "contentType": Terrasoft.ContentType.LONG_TEXT,
                    "caption": "Approval Reason",
                    "layout": { "column": 0, "row": 2, "colSpan": 24 }
                }
            },
            {
                "operation": "insert",
                "name": "UsrUrgentFlag",
                "parentName": "Header",
                "propertyName": "items",
                "values": {
                    "bindTo": "UsrUrgentFlag",
                    "contentType": Terrasoft.ContentType.BOOLEAN,
                    "caption": "Urgent Order",
                    "layout": { "column": 0, "row": 3, "colSpan": 12 }
                }
            },
            {
                "operation": "insert",
                "name": "UsrSendToErpButton",
                "parentName": "LeftContainer",
                "propertyName": "items",
                "values": {
                    "itemType": Terrasoft.ViewItemType.BUTTON,
                    "caption": "Sync to ERP",
                    "click": { "bindTo": "onSendToErpClick" }
                }
            }
        ]/**SCHEMA_DIFF*/
    };
});
