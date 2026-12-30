package com.encircle360.oss.kanzleibote.store;

import tools.jackson.databind.node.ObjectNode;

/** The record of an item and whether this call created it. */
public record Placed(ObjectNode item, boolean created) {}
